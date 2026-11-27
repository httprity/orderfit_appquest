import type { components as MobileContract } from './mobile-generated-api';

type MobileSchema = MobileContract['schemas'];
export type SandboxBundleView = MobileSchema['BundleView'];
export type SandboxApprovalView = MobileSchema['ApprovalView'];
export type SandboxExecuteRequest = MobileSchema['ExecuteBundleRequest'];
export type SandboxExecutionRunView = MobileSchema['ExecutionRunView'];

export type SandboxLifecycleState = 'unapproved' | 'approved' | 'pending' | 'recorded';

/**
 * Distinguish unapproved, approved, pending (in-flight or ambiguous), and recorded
 * sandbox execution states for a prepared action bundle.
 */
export function deriveSandboxLifecycleState(params: {
  approval: SandboxApprovalView | null | undefined;
  execution: SandboxExecutionRunView | null | undefined;
  isDispatching: boolean;
  isAmbiguous: boolean;
}): SandboxLifecycleState {
  if (params.execution?.status === 'recorded') return 'recorded';
  if (params.isDispatching || params.isAmbiguous) return 'pending';
  if (params.approval) return 'approved';
  return 'unapproved';
}

/**
 * Resolve the target bundle for an Order: an explicit bundleId if present,
 * otherwise the newest bundle returned for that Order.
 */
export function selectOrderBundle(
  bundles: readonly SandboxBundleView[] | undefined,
  requestedBundleId?: string | null,
  orderId?: string,
): SandboxBundleView | undefined {
  if (!bundles || bundles.length === 0) return undefined;
  const scoped = orderId ? bundles.filter((item) => item.order_id === orderId) : bundles;
  if (scoped.length === 0) return undefined;
  if (requestedBundleId) {
    return scoped.find((item) => item.id === requestedBundleId);
  }
  return scoped[0];
}

/**
 * True when a bundle is stale, expired, or superseded by a newer bundle on the Order.
 */
export function isBundleUnavailableForApproval(
  bundle: SandboxBundleView | undefined,
  latestBundleId?: string | null,
  nowMs: number = Date.now(),
): boolean {
  if (!bundle) return true;
  if (bundle.is_stale) return true;
  if (latestBundleId && bundle.id !== latestBundleId) return true;
  return new Date(bundle.expires_at).getTime() <= nowMs;
}

/**
 * True when an execution response is missing or inconclusive (network timeout / 5xx)
 * so the caller must preserve the Idempotency-Key and read or retry the original run.
 */
export function isAmbiguousExecutionError(error: unknown): boolean {
  if (!error || typeof error !== 'object') return false;
  const record = error as { name?: string; status?: number };
  if (record.name === 'NetworkError') return true;
  if (record.name === 'ApiError' && typeof record.status === 'number') {
    return record.status === 0 || record.status >= 500;
  }
  return false;
}

/**
 * Execute an approved sandbox bundle once and recover its persisted receipt if the
 * HTTP response is lost or times out.
 */
export async function dispatchSandboxBundle(params: {
  businessId: string;
  bundle: SandboxBundleView;
  approval: SandboxApprovalView;
  idempotencyKey: string;
  executeBundle: (
    businessId: string,
    bundleId: string,
    body: SandboxExecuteRequest,
    options: { idempotencyKey: string },
  ) => Promise<SandboxExecutionRunView>;
  fetchBundle: (businessId: string, bundleId: string) => Promise<SandboxBundleView>;
  fetchExecutionRun: (businessId: string, runId: string) => Promise<SandboxExecutionRunView>;
}): Promise<SandboxExecutionRunView> {
  const { businessId, bundle, approval, idempotencyKey, executeBundle, fetchBundle, fetchExecutionRun } = params;
  const body: SandboxExecuteRequest = {
    approval_id: approval.id,
    bundle_hash: bundle.bundle_hash,
    expected_version: bundle.order_version,
    expected_input_version: bundle.input_version,
    expected_financial_revision: bundle.financial_revision,
  };

  try {
    return await executeBundle(businessId, bundle.id, body, { idempotencyKey });
  } catch (error) {
    if (!isAmbiguousExecutionError(error)) {
      throw error;
    }
    try {
      const latestBundle = await fetchBundle(businessId, bundle.id);
      if (latestBundle.execution) {
        try {
          return await fetchExecutionRun(businessId, latestBundle.execution.id);
        } catch {
          return latestBundle.execution;
        }
      }
    } catch {
      // Fall through and rethrow the original ambiguous error so the caller keeps the idempotencyKey.
    }
    throw error;
  }
}
