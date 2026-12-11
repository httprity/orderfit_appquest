// Duplicate-cash regression checks for the persisted cash command slot (web storage path).
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';

const transpile = async (path) => ts.transpileModule(await readFile(new URL(path, import.meta.url), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;
const storeCode = await transpile('../src/lib/api/cash-command-store.ts');
const deviceCode = await transpile('../src/lib/device-store.ts');

// One browser localStorage shared by every "page load" (a reload re-evaluates the modules).
const local = new Map();
const localStorage = {
  getItem: (k) => (local.has(k) ? local.get(k) : null),
  setItem: (k, v) => local.set(k, String(v)),
  removeItem: (k) => local.delete(k),
};
let nextKey = 0;

function loadPage() {
  const deviceStore = {};
  runInNewContext(deviceCode, {
    exports: deviceStore,
    localStorage,
    require(name) {
      if (name === 'react-native') return { Platform: { OS: 'web' } };
      if (name === 'expo-secure-store') return {};
      throw new Error(`unexpected import ${name}`);
    },
  });
  const exports = {};
  const modules = {
    '@/lib/device-store': deviceStore,
    '@/lib/api/client': { newIdempotencyKey: () => `key-${++nextKey}` },
  };
  runInNewContext(storeCode, { exports, Promise, JSON, Date, require: (n) => modules[n] });
  return exports;
}

const user = 'owner@example.test';
const biz = '00000000-0000-4000-8000-0000000000b1';
const posting = { kind: 'posted', targetId: null, body: { direction: 'in', amount_minor: '150000', effective_date: '2026-12-10', reference: 'TRX-1' } };

// 1. The command and key are persisted before transmission.
let page = loadPage();
const first = await page.prepareCashCommand(user, biz, posting);
assert.equal(first.status, 'ready');
assert.equal(local.size, 1, 'command must be stored before it is sent');

// 2. Response lost after the server committed, then the page reloads: same key is recovered.
page = loadPage();
const recovered = await page.getPendingCashCommand(user, biz);
assert.equal(recovered.key, first.command.key);
assert.deepEqual(JSON.parse(JSON.stringify(recovered.body)), posting.body);

// 3. Re-entering the identical values while unresolved reuses the original key (server replays).
const retyped = await page.prepareCashCommand(user, biz, { ...posting, body: { ...posting.body } });
assert.equal(retyped.status, 'ready');
assert.equal(retyped.command.key, first.command.key);

// 4. A different cash write is refused until the pending one is resolved.
const other = { kind: 'expected', targetId: null, body: { direction: 'out', amount_minor: '5000', due_date: '2026-12-20', description: 'Rent', source: 'Lease' } };
const blocked = await page.prepareCashCommand(user, biz, other);
assert.equal(blocked.status, 'blocked');
assert.equal(blocked.pending.key, first.command.key);

// 5. Clearing with another key is a no-op; clearing with the right key releases the slot.
await page.clearCashCommand(user, biz, 'stale-key');
assert.equal((await page.getPendingCashCommand(user, biz)).key, first.command.key);
await page.clearCashCommand(user, biz, first.command.key);
assert.equal(await page.getPendingCashCommand(user, biz), null);
assert.equal(local.size, 0);

// 6. Intentionally recording a second, identical transaction after the first is confirmed
//    gets a new key, so the server records two distinct postings.
const second = await page.prepareCashCommand(user, biz, posting);
assert.equal(second.status, 'ready');
assert.notEqual(second.command.key, first.command.key);
await page.clearCashCommand(user, biz, second.command.key);

// 7. Concurrent submissions (double click / two handlers) cannot both claim the slot.
const [a, b] = await Promise.all([
  page.prepareCashCommand(user, biz, posting),
  page.prepareCashCommand(user, biz, other),
]);
assert.deepEqual([a.status, b.status], ['ready', 'blocked']);
const [c, d] = await Promise.all([
  page.prepareCashCommand(user, biz, posting),
  page.prepareCashCommand(user, biz, posting),
]);
assert.equal(c.command.key, a.command.key);
assert.equal(d.command.key, a.command.key);
await page.clearCashCommand(user, biz, a.command.key);

// 8. Slots are scoped to user and business.
await page.prepareCashCommand(user, biz, posting);
assert.equal(await page.getPendingCashCommand('other@example.test', biz), null);
assert.equal(await page.getPendingCashCommand(user, 'other-business'), null);
assert.equal((await page.prepareCashCommand(user, 'other-business', other)).status, 'ready');

// 9. Kinds with a target keep the target in the identity.
local.clear();
const settleA = await page.prepareCashCommand(user, biz, { kind: 'settle', targetId: 'ob-1', body: { amount_minor: '100', effective_date: '2026-12-01' } });
const settleB = await page.prepareCashCommand(user, biz, { kind: 'settle', targetId: 'ob-2', body: { amount_minor: '100', effective_date: '2026-12-01' } });
assert.equal(settleA.status, 'ready');
assert.equal(settleB.status, 'blocked');

console.log('check-cash-command-store: ok');
