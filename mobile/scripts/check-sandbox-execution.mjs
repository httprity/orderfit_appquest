import assert from 'node:assert/strict';

import {
  deriveSandboxLifecycleState,
  dispatchSandboxBundle,
  isAmbiguousExecutionError,
  isBundleUnavailableForApproval,
  selectOrderBundle,
} from '../src/lib/api/sandbox-execution.ts';

const baseBundle = {
  id: 'bundle-1',
  business_id: 'biz-1',
  order_id: 'order-1',
  evaluation_id: 'eval-1',
  snapshot_id: 'snap-1',
  order_version: 2,
  input_version: 3,
  financial_revision: 4,
  option_key: 'as_is',
  purpose: 'send_message',
  channel: 'email',
  sandbox_mode: true,
  recipient: 'buyer@example.com',
  subject: '[SANDBOX] OrderFit payment terms',
  body: 'Hello buyer',
  bundle_hash: 'a'.repeat(64),
  created_by: 'user-1',
  created_at: '2026-11-26T00:00:00Z',
  expires_at: '2026-11-27T00:00:00Z',
  is_stale: false,
  approval: null,
  execution: null,
};

const baseApproval = {
  id: 'approval-1',
  business_id: 'biz-1',
  bundle_id: 'bundle-1',
  order_id: 'order-1',
  bundle_hash: baseBundle.bundle_hash,
  decision: 'approved',
  step_up_grant_id: 'grant-1',
  approved_by: 'user-1',
  approved_at: '2026-11-26T00:01:00Z',
};

const baseRun = {
  id: 'run-1',
  business_id: 'biz-1',
  bundle_id: 'bundle-1',
  approval_id: 'approval-1',
  order_id: 'order-1',
  bundle_hash: baseBundle.bundle_hash,
  purpose: 'send_message',
  channel: 'email',
  sandbox_mode: true,
  status: 'recorded',
  recipient: 'buyer@example.com',
  subject: '[SANDBOX] OrderFit payment terms',
  body: 'Hello buyer',
  receipt: {
    mode: 'sandbox',
    simulated_transport: 'none',
    channel: 'email',
    purpose: 'send_message',
    recipient: 'buyer@example.com',
    subject: '[SANDBOX] OrderFit payment terms',
    bundle_hash: baseBundle.bundle_hash,
    approval_id: 'approval-1',
    recorded_at: '2026-11-26T00:02:00Z',
  },
  executed_by: 'user-1',
  executed_at: '2026-11-26T00:02:00Z',
};

// 1. Lifecycle states distinguish unapproved, approved, pending, and recorded
assert.equal(
  deriveSandboxLifecycleState({
    approval: null,
    execution: null,
    isDispatching: false,
    isAmbiguous: false,
  }),
  'unapproved',
);
assert.equal(
  deriveSandboxLifecycleState({
    approval: baseApproval,
    execution: null,
    isDispatching: false,
    isAmbiguous: false,
  }),
  'approved',
);
assert.equal(
  deriveSandboxLifecycleState({
    approval: baseApproval,
    execution: null,
    isDispatching: true,
    isAmbiguous: false,
  }),
  'pending',
);
assert.equal(
  deriveSandboxLifecycleState({
    approval: baseApproval,
    execution: null,
    isDispatching: false,
    isAmbiguous: true,
  }),
  'pending',
);
assert.equal(
  deriveSandboxLifecycleState({
    approval: baseApproval,
    execution: baseRun,
    isDispatching: false,
    isAmbiguous: true,
  }),
  'recorded',
);

// 2. Ambiguous error classification
assert.equal(isAmbiguousExecutionError({ name: 'NetworkError' }), true);
assert.equal(isAmbiguousExecutionError({ name: 'ApiError', status: 503 }), true);
assert.equal(isAmbiguousExecutionError({ name: 'ApiError', status: 0 }), true);
assert.equal(isAmbiguousExecutionError({ name: 'ApiError', status: 409 }), false);
assert.equal(isAmbiguousExecutionError({ name: 'ApiError', status: 403 }), false);

// 3. Normal dispatch forwards exact versions & idempotencyKey
{
  let seenArgs = null;
  const run = await dispatchSandboxBundle({
    businessId: 'biz-1',
    bundle: baseBundle,
    approval: baseApproval,
    idempotencyKey: 'key-123',
    executeBundle: async (b, bundleId, body, opts) => {
      seenArgs = { b, bundleId, body, opts };
      return baseRun;
    },
    fetchBundle: async () => {
      throw new Error('should not fetchBundle on success');
    },
    fetchExecutionRun: async () => {
      throw new Error('should not fetchExecutionRun on success');
    },
  });
  assert.equal(run.id, 'run-1');
  assert.deepEqual(seenArgs, {
    b: 'biz-1',
    bundleId: 'bundle-1',
    body: {
      approval_id: 'approval-1',
      bundle_hash: baseBundle.bundle_hash,
      expected_version: 2,
      expected_input_version: 3,
      expected_financial_revision: 4,
    },
    opts: { idempotencyKey: 'key-123' },
  });
}

// 4. Ambiguous timeout recovers persisted run via fetchBundle -> fetchExecutionRun
{
  const run = await dispatchSandboxBundle({
    businessId: 'biz-1',
    bundle: baseBundle,
    approval: baseApproval,
    idempotencyKey: 'key-123',
    executeBundle: async () => {
      const err = new Error('timeout');
      err.name = 'NetworkError';
      throw err;
    },
    fetchBundle: async () => ({
      ...baseBundle,
      approval: baseApproval,
      execution: baseRun,
    }),
    fetchExecutionRun: async (b, runId) => {
      assert.equal(b, 'biz-1');
      assert.equal(runId, 'run-1');
      return baseRun;
    },
  });
  assert.equal(run.id, 'run-1');
  assert.equal(run.status, 'recorded');
}

// 5. Ambiguous timeout where server has not recorded yet rethrows so caller preserves key and shows pending
{
  await assert.rejects(
    () =>
      dispatchSandboxBundle({
        businessId: 'biz-1',
        bundle: baseBundle,
        approval: baseApproval,
        idempotencyKey: 'key-123',
        executeBundle: async () => {
          const err = new Error('gateway timeout');
          err.name = 'ApiError';
          err.status = 504;
          throw err;
        },
        fetchBundle: async () => ({
          ...baseBundle,
          approval: baseApproval,
          execution: null,
        }),
        fetchExecutionRun: async () => {
          throw new Error('should not fetchExecutionRun when execution is null');
        },
      }),
    (err) => err.name === 'ApiError' && err.status === 504,
  );
}

// 6. Client conflict (409) does not attempt recovery and rethrows immediately
{
  await assert.rejects(
    () =>
      dispatchSandboxBundle({
        businessId: 'biz-1',
        bundle: baseBundle,
        approval: baseApproval,
        idempotencyKey: 'key-123',
        executeBundle: async () => {
          const err = new Error('stale');
          err.name = 'ApiError';
          err.status = 409;
          throw err;
        },
        fetchBundle: async () => {
          throw new Error('should not fetchBundle on 409');
        },
        fetchExecutionRun: async () => {
          throw new Error('should not fetchExecutionRun on 409');
        },
      }),
    (err) => err.name === 'ApiError' && err.status === 409,
  );
}

// 7. Order-scoped bundle discovery & superseded guard
{
  const older = {
    ...baseBundle,
    id: 'bundle-old',
    created_at: '2026-11-26T00:00:00Z',
    is_stale: true,
    execution: baseRun,
  };
  const newer = {
    ...baseBundle,
    id: 'bundle-new',
    created_at: '2026-11-26T01:00:00Z',
    is_stale: false,
  };
  const list = [newer, older];
  assert.equal(selectOrderBundle(list, undefined, 'order-1')?.id, 'bundle-new');
  assert.equal(selectOrderBundle(list, 'bundle-old', 'order-1')?.id, 'bundle-old');
  assert.equal(selectOrderBundle(list, 'missing-id', 'order-1'), undefined);
  assert.equal(selectOrderBundle(list, undefined, 'other-order'), undefined);

  const nowMs = Date.parse('2026-11-26T12:00:00Z');
  assert.equal(isBundleUnavailableForApproval(newer, 'bundle-new', nowMs), false);
  assert.equal(isBundleUnavailableForApproval(older, 'bundle-new', nowMs), true);
  assert.equal(
    isBundleUnavailableForApproval(
      { ...newer, expires_at: '2026-11-26T11:00:00Z' },
      'bundle-new',
      nowMs,
    ),
    true,
  );
  assert.equal(
    isBundleUnavailableForApproval(
      { ...newer, id: 'bundle-other' },
      'bundle-new',
      nowMs,
    ),
    true,
  );
}

console.log('check-sandbox-execution: all assertions passed');
