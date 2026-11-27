import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript";

class ApiError extends Error {
  constructor(status, message = `HTTP ${status}`) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function loadTs(relPath, requires = {}) {
  const mod = { exports: {} };
  const code = ts.transpileModule(
    readFileSync(new URL(relPath, import.meta.url), "utf8"),
    { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } },
  ).outputText;
  vm.runInNewContext(code, {
    module: mod,
    exports: mod.exports,
    require: (name) => requires[name],
    encodeURIComponent,
    Set,
    Promise,
  });
  return mod.exports;
}

test("resolveDealId returns UUID directly without listing deals", async () => {
  const { resolveDealId } = loadTs("../lib/record-recovery.ts", {
    "./orderfit-api": { ApiError },
  });
  const calls = [];
  const uuid = "123e4567-e89b-12d3-a456-426614174000";
  const resolved = await resolveDealId("biz-1", uuid, async (path) => {
    calls.push(path);
    return { items: [], next_cursor: null };
  });
  assert.equal(resolved, uuid);
  assert.deepEqual(calls, []);
});

test("resolveDealId resolves public_ref via scoped query and follows cursors beyond page 1", async () => {
  const { resolveDealId } = loadTs("../lib/record-recovery.ts", {
    "./orderfit-api": { ApiError },
  });
  const calls = [];
  const targetId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  const resolved = await resolveDealId("biz-1", "PO-105", async (path) => {
    calls.push(path);
    if (!path.includes("cursor=")) {
      return {
        items: [{ id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", public_ref: "PO-001" }],
        next_cursor: "cursor-page-2",
      };
    }
    return {
      items: [{ id: targetId, public_ref: "po-105" }],
      next_cursor: null,
    };
  });
  assert.equal(resolved, targetId);
  assert.equal(calls.length, 2);
  assert.ok(calls[0].includes("/businesses/biz-1/deals?public_ref=PO-105&limit=50"));
  assert.ok(calls[1].includes("cursor=cursor-page-2"));
});

test("resolveDealId propagates transient errors instead of returning null", async () => {
  const { resolveDealId } = loadTs("../lib/record-recovery.ts", {
    "./orderfit-api": { ApiError },
  });
  await assert.rejects(
    resolveDealId("biz-1", "PO-105", async () => {
      throw new ApiError(503, "Service unavailable");
    }),
    (err) => err instanceof ApiError && err.status === 503,
  );
});

test("resolveDealId prefers the exact reference across pages", async () => {
  const { resolveDealId } = loadTs("../lib/record-recovery.ts", {
    "./orderfit-api": { ApiError },
  });
  const resolved = await resolveDealId("biz-1", " PO-105 ", async (path) => {
    if (!path.includes("cursor=")) {
      return { items: [{ id: "variant", public_ref: "po-105" }], next_cursor: "next" };
    }
    return { items: [{ id: "exact", public_ref: " PO-105 " }] };
  });
  assert.equal(resolved, "exact");
});

test("resolveDealId rejects ambiguous normalized references", async () => {
  const { resolveDealId } = loadTs("../lib/record-recovery.ts", {
    "./orderfit-api": { ApiError },
  });
  await assert.rejects(resolveDealId("biz-1", "PO-105", async () => ({
    items: [{ id: "lower", public_ref: "po-105" }, { id: "padded", public_ref: " PO-105 " }],
  })), /Multiple orders match this reference/);
});

test("classifyReviewError distinguishes permission, readiness, and transient failures", () => {
  const { classifyReviewError } = loadTs("../lib/record-recovery.ts", {
    "./orderfit-api": { ApiError },
  });

  const perm = classifyReviewError(new ApiError(403, "Forbidden"));
  assert.equal(perm.kind, "permission");
  assert.equal(perm.retryable, false);

  const readiness = classifyReviewError(new ApiError(409, "Order is already committed"));
  assert.equal(readiness.kind, "readiness");
  assert.equal(readiness.retryable, false);

  const serverErr = classifyReviewError(new ApiError(502, "Bad gateway"));
  assert.equal(serverErr.kind, "transient");
  assert.equal(serverErr.retryable, true);

  const netErr = classifyReviewError(new TypeError("Failed to fetch"));
  assert.equal(netErr.kind, "transient");
  assert.equal(netErr.retryable, true);
});

test("listActionsPage passes cursor and limit, and listActions pages beyond 20 pages", async () => {
  const calls = [];
  const api = loadTs("../lib/approval-api.ts", {
    "./orderfit-api": {
      mutate: async () => ({}),
      get: async (path) => {
        calls.push(path);
        const match = path.match(/cursor=(\d+)/);
        const page = match ? Number(match[1]) : 0;
        return {
          items: [{ id: `act-${page}` }],
          next_cursor: page < 21 ? String(page + 1) : null,
        };
      },
    },
  });

  const single = await api.listActionsPage("biz-1", "deal-1", "5", 25);
  assert.equal(calls[0], "/businesses/biz-1/deals/deal-1/actions?limit=25&cursor=5");
  assert.equal(single.next_cursor, "6");

  calls.length = 0;
  const all = await api.listActions("biz-1", "deal-1");
  assert.equal(all.length, 22);
  assert.equal(all[21].id, "act-21");
});
