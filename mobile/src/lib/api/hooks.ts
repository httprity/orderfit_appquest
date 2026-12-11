import { cashForecastKey, cashPostingsKey } from '@/lib/api/cash-query-keys';
import { useRef } from 'react';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';

import { applinkApi, type SmsAlertResult, type SubscriptionView } from '@/lib/api/applink';
import { ApiError, NetworkError, newIdempotencyKey } from '@/lib/api/client';
import {
  orderfitApi,
  type MobileApprovalView,
  type MobileApproveBundleRequest,
  type MobileBundleView,
  type MobileCashSeriesView,
  type MobileConfirmedSnapshotView,
  type MobileConfirmOrderInputs,
  type MobileCreateOrder,
  type MobileCustomerView,
  type MobileEvaluateOrderRequest,
  type MobileEvaluationView,
  type MobileExecutionRunView,
  type MobileOperationView,
  type MobileOrderReviewView,
  type MobileOrderView,
  type MobilePrepareBundleRequest,
  type MobileCashPostingView,
  type MobileCorrectSettlement,
  type MobileObligationSummaryView,
  type MobileRecordSettlement,
  type MobileRecordUnallocatedCash,
  type MobileSettlementReceiptView,
  type MobileReopenOrder,
  type MobileUpdateOrder,
  type MobileWhatIfRequest,
  type MobileWhatIfResponse,
} from '@/lib/api/orderfit';
import { dispatchSandboxBundle } from '@/lib/api/sandbox-execution';
import type { BundleView, CashEventInput, CashEventView, DealView, DraftInputs, EvaluationResultV1, ExpectedVersions, Review, SnapshotConfirmed, Operation, OperationAccepted, PreparationState, PreparedMessage, ReplyDecision, Series, Strategy } from '@/lib/api/screen-types';
import { useSession } from '@/lib/auth/session';
import { config } from '@/lib/config';
import { mockApparelPreview, mockOrderBook, type Scenario } from '@/lib/mock/apparel-what-if';
import * as fitEngine from '@/lib/mock/order-fitting';
import type { AdvancePolicy, FitAction, FitResult, FitSearch, Recommendation } from '@/lib/mock/order-fitting';
import { readPolicy, writePolicy, type StoredPolicy } from '@/lib/mock/policy-store';
import * as mock from '@/lib/mock/data';

const isMock = config.dataMode === 'mock';
const wait = <T,>(v: T, ms = 350) => new Promise<T>((r) => setTimeout(() => r(v), ms));
const page = <T,>(items: T[]) => ({ items, next_cursor: null });
const mockCreatedCustomers = new Map<string, MobileCustomerView & { version: number }>();
const mockRecordedEvents = new Map<string, CashEventView>();
const orderVersions = (d: DealView | Review | SnapshotConfirmed): ExpectedVersions => ({ expected_version: d.version, expected_input_version: d.input_version, expected_financial_revision: d.financial_revision });

export type Role = 'viewer' | 'auditor' | 'commercial_lead' | 'risk_officer' | 'owner';

/** Business id for the signed-in session (mock id in mock mode). */
export function useBusinessId(): string {
  const { state } = useSession();
  if (state.status !== 'signed-in' || !state.businessId) throw new Error('An active business is required');
  return state.businessId;
}

export function useRole(): Role {
  const { state } = useSession();
  return state.status === 'signed-in' ? state.role : 'viewer';
}

export const canWrite = (role: Role) => role === 'owner' || role === 'commercial_lead' || role === 'risk_officer';
export const canManageCash = (role: Role) => role === 'owner' || role === 'risk_officer';
export const canPrepare = canWrite;
export const canAudit = (role: Role) => canManageCash(role) || role === 'auditor';
export const canApprove = (role: Role) => role === 'owner' || role === 'risk_officer';

export function canPrepareTerms(deal: DealView | undefined) {
  return !!deal?.live_evaluation_id && ['awaiting_approval', 'awaiting_reply'].includes(deal.status) && !deal.is_stale && !deal.findings.some((f) => f.blocking);
}

export function demoAdvanceTerms(evaluationId: string | undefined, optionKey: string | undefined) {
  if (!isMock || evaluationId !== 'ev-a104') return undefined;
  return optionKey === 'dep_40' || optionKey === 'dep_40_day8' ? mock.mockAdvanceTerms[optionKey] : undefined;
}

export const useOverview = (enabled = true) => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['overview', b], enabled: enabled && isMock, queryFn: () => wait(mock.mockOverview) });
};

export const useDeals = (enabled = true) => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['deals', b], enabled: enabled && isMock, queryFn: () => {
    const { drafts } = mockOrderBook(b);
    return wait(page([...drafts.values(), ...mock.mockDeals.filter((d) => !drafts.has(d.id))]));
  } });
};

export function useOrders() {
  const b = useBusinessId();
  return useInfiniteQuery({
    queryKey: ['orders', b],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) => orderfitApi.orders(b, pageParam, signal),
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

export const useOrder = (id: string) => {
  const b = useBusinessId();
  return useQuery<MobileOrderView>({
    queryKey: ['order', b, id],
    enabled: !isMock && !!id,
    queryFn: () => orderfitApi.order(b, id),
  });
};

export const useStandaloneOrderReview = (id: string) => {
  const b = useBusinessId();
  return useQuery<MobileOrderReviewView>({
    queryKey: ['order-review', b, id],
    enabled: !isMock && !!id,
    queryFn: () => orderfitApi.orderReview(b, id),
  });
};

export function useOrderCoverageRequirement(
  id: string, inputVersion?: number, financialRevision?: number,
) {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['order-coverage', b, id, inputVersion, financialRevision],
    enabled: !isMock && !!b && !!id && inputVersion !== undefined && financialRevision !== undefined,
    queryFn: () => orderfitApi.orderCoverageRequirement(b, id),
  });
}

export function useOrderCancellations(orderId: string, enabled = true) {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['order-cancellations', b, orderId],
    queryFn: () => orderfitApi.orderCancellations(b, orderId),
    enabled: !isMock && !!b && !!orderId && enabled,
  });
}

export function useMobileCheques(enabled = true) {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['mobile-cheques', b],
    queryFn: () => orderfitApi.cheques(b),
    enabled: !isMock && !!b && enabled,
  });
}

export function useRecordOrderCancellation(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<
    import('./orderfit').MobileOrderCancellationView,
    Error,
    { body: import('./orderfit').MobileRecordOrderCancellation; key: string }
  >({
    mutationFn: ({ body, key }) =>
      orderfitApi.recordOrderCancellation(b, orderId, body, { idempotencyKey: key }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-cancellations', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['cancellation-flows', b] });
      void qc.invalidateQueries({ queryKey: ['orders', b] });
      void qc.invalidateQueries({ queryKey: ['mobile-obligations', b] });
      void qc.invalidateQueries({ queryKey: cashForecastKey(b) });
      void qc.invalidateQueries({ queryKey: ['mobile-cheques', b] });
      void qc.invalidateQueries({ queryKey: cashPostingsKey(b) });
      void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b] });
    },
  });
}

export function useCorrectOrderCancellation(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<
    import('./orderfit').MobileOrderCancellationView,
    Error,
    { cancellationId: string; body: import('./orderfit').MobileCorrectOrderCancellation; key: string }
  >({
    mutationFn: ({ cancellationId, body, key }) =>
      orderfitApi.correctOrderCancellation(b, orderId, cancellationId, body, { idempotencyKey: key }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-cancellations', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['cancellation-flows', b] });
      void qc.invalidateQueries({ queryKey: ['orders', b] });
      void qc.invalidateQueries({ queryKey: ['mobile-obligations', b] });
      void qc.invalidateQueries({ queryKey: cashForecastKey(b) });
      void qc.invalidateQueries({ queryKey: cashPostingsKey(b) });
      void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b] });
    },
  });
}

export function useCancellationFlows(enabled = true) {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['cancellation-flows', b],
    queryFn: () => orderfitApi.cancellationFlows(b),
    enabled: !isMock && !!b && enabled,
  });
}

export function useRecordCancellationFlowPosting() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<
    import('./orderfit').MobileCancellationFlowPostingReceiptView,
    Error,
    { flowId: string; body: import('./orderfit').MobileRecordCancellationFlowPosting; key: string }
  >({
    mutationFn: ({ flowId, body, key }) =>
      orderfitApi.recordCancellationFlowPosting(b, flowId, body, { idempotencyKey: key }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['cancellation-flows', b] });
      void qc.invalidateQueries({ queryKey: ['order-cancellations', b] });
      void qc.invalidateQueries({ queryKey: cashPostingsKey(b) });
      void qc.invalidateQueries({ queryKey: ['mobile-obligations', b] });
      void qc.invalidateQueries({ queryKey: cashForecastKey(b) });
      void qc.invalidateQueries({ queryKey: ['order-review', b] });
      void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b] });
    },
  });
}

export function useAcceptOrder(orderId: string) {
  const businessId = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ evaluationId, key }: { evaluationId: string; key: string }) =>
      orderfitApi.acceptOrder(businessId, orderId, { evaluation_id: evaluationId }, { idempotencyKey: key }),
    onSettled: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['order', businessId] }),
        qc.invalidateQueries({ queryKey: ['order-review', businessId] }),
        qc.invalidateQueries({ queryKey: ['orders', businessId] }),
        qc.invalidateQueries({ queryKey: cashForecastKey(businessId) }),
        qc.invalidateQueries({ queryKey: ['mobile-evaluation', businessId] }),
      ]);
    },
  });
}

export function useUpdateOrder(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<MobileOrderView, Error, { body: MobileUpdateOrder; key: string }>({
    mutationFn: ({ body, key }) => orderfitApi.updateOrder(b, orderId, body, { idempotencyKey: key }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['orders', b] });
      void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b] });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
        void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      }
    },
  });
}

export function useReopenStandaloneOrder(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<MobileOrderView, Error, { body: MobileReopenOrder; key: string }>({
    mutationFn: ({ body, key }) => orderfitApi.reopenOrder(b, orderId, body, { idempotencyKey: key }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['orders', b] });
      void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b] });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
        void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      }
    },
  });
}

export function useConfirmOrderInputs(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<MobileConfirmedSnapshotView, Error, { body: MobileConfirmOrderInputs; key: string }>({
    mutationFn: ({ body, key }) => orderfitApi.confirmOrder(b, orderId, body, { idempotencyKey: key }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['orders', b] });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
        void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      }
    },
  });
}

export function useEvaluateOrder(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<MobileOperationView, Error, { body: MobileEvaluateOrderRequest; key: string }>({
    mutationFn: ({ body, key }) => orderfitApi.evaluateOrder(b, orderId, body, { idempotencyKey: key }),
    onSuccess: async (op) => {
      void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-operations', b, orderId] });
      if (op.evaluation_id) {
        void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b, op.evaluation_id] });
      }
      await qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
    },
    onError: (error) => {
      void qc.invalidateQueries({ queryKey: ['order-operations', b, orderId] });
      if (error instanceof ApiError && error.status === 409) {
        void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
        void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
      }
    },
  });
}

export function useOrderWhatIf(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<MobileWhatIfResponse, Error, MobileWhatIfRequest>({
    mutationFn: (body) => orderfitApi.previewOrderWhatIf(b, orderId, body),
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) {
        void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
        void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
        void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b] });
      }
    },
  });
}

export const useOrderOperations = (orderId: string) => {
  const b = useBusinessId();
  return useQuery<MobileOperationView[]>({
    queryKey: ['order-operations', b, orderId],
    enabled: !isMock && !!orderId,
    queryFn: () => orderfitApi.orderOperations(b, orderId),
  });
};

export function useResumeMobileOperation(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<MobileOperationView, Error, string>({
    mutationFn: (operationId) => orderfitApi.resumeOperation(b, operationId),
    onSuccess: async (op) => {
      void qc.invalidateQueries({ queryKey: ['order', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-operations', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['mobile-operation', b, op.operation_id] });
      if (op.evaluation_id) {
        void qc.invalidateQueries({ queryKey: ['mobile-evaluation', b, op.evaluation_id] });
      }
      await qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
    },
  });
}

export const useMobileOperation = (operationId: string | null | undefined) => {
  const b = useBusinessId();
  return useQuery<MobileOperationView>({
    queryKey: ['mobile-operation', b, operationId],
    enabled: !isMock && !!operationId,
    queryFn: () => orderfitApi.mobileOperation(b, operationId as string),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === 'succeeded' || status === 'failed' ? false : 1000;
    },
  });
};

export const useMobileEvaluation = (evaluationId: string | null | undefined) => {
  const b = useBusinessId();
  return useQuery<MobileEvaluationView>({
    queryKey: ['mobile-evaluation', b, evaluationId],
    enabled: !isMock && !!evaluationId,
    queryFn: () => orderfitApi.mobileEvaluation(b, evaluationId as string),
  });
};

export const useMobileSeries = (
  evaluationId: string | null | undefined,
  optionKey: string,
  scenario: 'base' | 'downside' | 'severe' = 'base',
) => {
  const b = useBusinessId();
  return useQuery<MobileCashSeriesView>({
    queryKey: ['mobile-series', b, evaluationId, optionKey, scenario],
    enabled: !isMock && !!evaluationId && !!optionKey,
    queryFn: () => orderfitApi.mobileSeries(b, evaluationId as string, optionKey, scenario),
  });
};

export const useMobileObligations = () => {
  const b = useBusinessId();
  return useQuery<MobileObligationSummaryView[]>({
    queryKey: ['mobile-obligations', b],
    enabled: !isMock,
    queryFn: () => orderfitApi.mobileObligations(b),
  });
};

export const useMobileCashPostings = () => {
  const b = useBusinessId();
  return useQuery<MobileCashPostingView[]>({
    queryKey: cashPostingsKey(b),
    enabled: !isMock,
    queryFn: () => orderfitApi.mobileCashPostings(b),
  });
};

export function useRecordSettlement() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<
    MobileSettlementReceiptView,
    Error,
    { obligationId: string; body: MobileRecordSettlement; key: string }
  >({
    mutationFn: ({ obligationId, body, key }) =>
      orderfitApi.recordSettlement(b, obligationId, body, { idempotencyKey: key }),
    onSettled: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['mobile-obligations', b] }),
        qc.invalidateQueries({ queryKey: cashPostingsKey(b) }),
        qc.invalidateQueries({ queryKey: cashForecastKey(b) }),
        qc.invalidateQueries({ queryKey: ['order-review', b] }),
        qc.invalidateQueries({ queryKey: ['order', b] }),
        qc.invalidateQueries({ queryKey: ['orders', b] }),
      ]);
    },
  });
}

export function useRecordUnallocatedCash() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<MobileCashPostingView, Error, { body: MobileRecordUnallocatedCash; key: string }>({
    mutationFn: ({ body, key }) =>
      orderfitApi.recordUnallocatedCash(b, body, { idempotencyKey: key }),
    onSettled: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: cashPostingsKey(b) }),
        qc.invalidateQueries({ queryKey: cashForecastKey(b) }),
        qc.invalidateQueries({ queryKey: ['order-review', b] }),
        qc.invalidateQueries({ queryKey: ['order', b] }),
        qc.invalidateQueries({ queryKey: ['orders', b] }),
      ]);
    },
  });
}

export function useCorrectSettlement() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<
    MobileSettlementReceiptView,
    Error,
    { settlementId: string; body: MobileCorrectSettlement; key: string }
  >({
    mutationFn: ({ settlementId, body, key }) =>
      orderfitApi.correctSettlement(b, settlementId, body, { idempotencyKey: key }),
    onSettled: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['mobile-obligations', b] }),
        qc.invalidateQueries({ queryKey: cashPostingsKey(b) }),
        qc.invalidateQueries({ queryKey: cashForecastKey(b) }),
        qc.invalidateQueries({ queryKey: ['order-review', b] }),
        qc.invalidateQueries({ queryKey: ['order', b] }),
        qc.invalidateQueries({ queryKey: ['orders', b] }),
      ]);
    },
  });
}

export function usePrepareMobileBundle(orderId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ body, key }: { body: MobilePrepareBundleRequest; key: string }) =>
      orderfitApi.mobilePrepareBundle(b, orderId, body, { idempotencyKey: key }),
    onSuccess: (bundle) => {
      qc.setQueryData(['mobile-bundle', b, bundle.id], bundle);
      void qc.invalidateQueries({ queryKey: ['mobile-order-bundles', b, orderId] });
    },
  });
}

export const useMobileOrderBundles = (orderId: string | null | undefined) => {
  const b = useBusinessId();
  return useQuery<MobileBundleView[]>({
    queryKey: ['mobile-order-bundles', b, orderId],
    enabled: !isMock && !!orderId,
    queryFn: () => orderfitApi.mobileOrderBundles(b, orderId as string),
  });
};

export const useMobileBundle = (bundleId: string | null | undefined) => {
  const b = useBusinessId();
  return useQuery<MobileBundleView>({
    queryKey: ['mobile-bundle', b, bundleId],
    enabled: !isMock && !!bundleId,
    queryFn: () => orderfitApi.mobileBundle(b, bundleId as string),
  });
};

export function useApproveMobileBundle(orderId: string, bundle: MobileBundleView | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  const commandRef = useRef<{ scope: string; key: string; grantId?: string } | null>(null);
  return useMutation({
    mutationFn: async (password: string) => {
      if (!bundle) throw new Error('Missing bundle');
      const scope = `${b}:${bundle.id}:${bundle.bundle_hash}`;
      if (commandRef.current?.scope !== scope) {
        commandRef.current = { scope, key: newIdempotencyKey() };
      }
      const cmd = commandRef.current;
      if (!cmd.grantId) {
        const stepUp = await orderfitApi.mobileStepUp({
          business_id: b,
          bundle_id: bundle.id,
          bundle_hash: bundle.bundle_hash,
          purpose: 'send_message',
          password,
        });
        cmd.grantId = stepUp.grant_id;
      }
      const body: MobileApproveBundleRequest = {
        bundle_id: bundle.id,
        bundle_hash: bundle.bundle_hash,
        step_up_grant_id: cmd.grantId,
        expected_version: bundle.order_version,
        expected_input_version: bundle.input_version,
        expected_financial_revision: bundle.financial_revision,
      };
      try {
        return await orderfitApi.mobileApproveBundle(b, bundle.id, body, { idempotencyKey: cmd.key });
      } catch (error) {
        if (!(error instanceof NetworkError) && error instanceof ApiError && error.status < 500) {
          cmd.grantId = undefined;
          cmd.key = newIdempotencyKey();
        }
        throw error;
      }
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['mobile-bundle', b, bundle?.id] });
      void qc.invalidateQueries({ queryKey: ['mobile-order-bundles', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
    },
  });
}

export const useMobileExecutionRun = (runId: string | null | undefined) => {
  const b = useBusinessId();
  return useQuery<MobileExecutionRunView>({
    queryKey: ['mobile-execution-run', b, runId],
    enabled: !isMock && !!runId,
    queryFn: () => orderfitApi.mobileExecutionRun(b, runId as string),
  });
};

export function useExecuteMobileBundle(
  orderId: string,
  bundle: MobileBundleView | undefined,
  approval: MobileApprovalView | null | undefined,
) {
  const b = useBusinessId();
  const qc = useQueryClient();
  const commandRef = useRef<{ scope: string; key: string } | null>(null);
  return useMutation({
    mutationFn: async () => {
      if (!bundle || !approval) throw new Error('Missing approved bundle');
      const scope = `${b}:${bundle.id}:${approval.id}:${bundle.bundle_hash}`;
      if (commandRef.current?.scope !== scope) {
        commandRef.current = { scope, key: newIdempotencyKey() };
      }
      const cmd = commandRef.current;
      return dispatchSandboxBundle({
        businessId: b,
        bundle,
        approval,
        idempotencyKey: cmd.key,
        executeBundle: orderfitApi.mobileExecuteBundle,
        fetchBundle: orderfitApi.mobileBundle,
        fetchExecutionRun: orderfitApi.mobileExecutionRun,
      });
    },
    onSuccess: (run) => {
      qc.setQueryData(['mobile-execution-run', b, run.id], run);
      void qc.invalidateQueries({ queryKey: ['mobile-bundle', b, bundle?.id] });
      void qc.invalidateQueries({ queryKey: ['mobile-order-bundles', b, orderId] });
      void qc.invalidateQueries({ queryKey: ['order-review', b, orderId] });
    },
  });
}

export const useDeal = (id: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['deal', b, id],
    enabled: isMock && !!id,
    queryFn: () => wait(mockOrderBook(b).drafts.get(id) ?? mock.mockDeals.find((d) => d.id === id)).then((d) => { if (!d) throw new ApiError('Order not found', 'NOT_FOUND', 404); return d; }),
  });
};

export const useEvaluation = (evaluationId: string | null | undefined, dealId: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['evaluation', b, evaluationId],
    enabled: isMock && !!evaluationId,
    queryFn: (): Promise<EvaluationResultV1> => wait(mockOrderBook(b).evaluations.get(dealId) ?? (dealId === 'deal-a104' ? mock.mockEvaluation(dealId) : mock.evaluateDraft(mock.mockDeals.find((d) => d.id === dealId)!))),
  });
};

export const useSeries = (evaluationId: string | null | undefined, optionKey: string, scenario: 'base' | 'downside' | 'severe' = 'base') => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['series', b, evaluationId, optionKey, scenario],
    enabled: isMock && !!evaluationId,
    queryFn: (): Promise<Series> => wait(evaluationId === 'ev-a104' ? mock.mockSeriesFor(optionKey, scenario) : mock.draftSeries((mockOrderBook(b).drafts.get(evaluationId!.slice(3)) ?? mock.mockDeals.find((d) => d.id === evaluationId!.slice(3)))!), 150),
  });
};

export const useCashFlow = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['cashflow', b], enabled: isMock, queryFn: (): Promise<Series> => wait(mock.mockCashFlow) });
};

export const useCashEvents = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['cash-events', b], enabled: isMock, queryFn: () => wait(page([...mockRecordedEvents.values(), ...mock.mockCashEvents.items])) });
};

function demoMessagesFor(b: string, id: string): PreparedMessage[] {
  const result = mockOrderBook(b).evaluations.get(id);
  if (!result) return mock.mockMessages.filter((message) => message.identity.deal_id === id);
  const deal = mockOrderBook(b).drafts.get(id);
  const partyId = deal?.inputs.customer_id;
  if (!deal || !partyId) return [];
  const buyer = mockCreatedCustomers.get(partyId) ?? mock.mockCustomers.items
    .map(({ id, customer, version }) => ({ id, name: customer.name, version }))
    .find((customer) => customer.id === partyId);
  return mock.prepareDraftMessages(deal, result, buyer);
}

export const useMessages = (dealId: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['messages', b, dealId],
    enabled: isMock && !!dealId,
    queryFn: () => wait(page<PreparedMessage>(demoMessagesFor(b, dealId))),
  });
};

export function usePreparation(id: string) {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['preparation', b, id],
    enabled: isMock && !!id,
    queryFn: () => wait<PreparationState>({ deal_id: id, messages: demoMessagesFor(b, id), replies: [], acceptances: [], forks: [], operations: [], has_more: false }),
  });
}

export function useMockDispatch(id: string) {
  const b = useBusinessId();
  const q = usePreparation(id);
  return q.isSuccess && isMock ? mockOrderBook(b).dispatches.get(id) : undefined;
}

export function useReplyWorkflow(deal: DealView | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (command: { kind: 'intake'; message: PreparedMessage; body: string; key: string } | { kind: 'review'; replyId: string; decision: ReplyDecision['decision']; candidateIds: readonly string[]; reason: string; key: string }) => {
      if (!deal || isMock) throw new Error('Reply review unavailable');
      if (command.kind === 'review') {
        await orderfitApi.reviewReply(b, deal.id, command.replyId, { ...orderVersions(deal), candidate_ids: command.candidateIds, decision: command.decision, reason: command.reason }, { idempotencyKey: command.key });
      } else {
        const operation = await orderfitApi.intakeReply(b, deal.id, { ...orderVersions(deal), ask_message_id: command.message.identity.message_id, party_id: command.message.identity.party_id, body: command.body }, { idempotencyKey: command.key });
        const result = await pollOperation(b, operation);
        if (result.status !== 'succeeded' || result.result?.kind !== 'completed') throw new ApiError('Reply did not complete', 'REPLY_NOT_COMPLETED', 0);
      }
    },
    onSettled: () => { void qc.invalidateQueries({ queryKey: ['preparation', b, deal?.id] }); void qc.invalidateQueries({ queryKey: ['deal', b, deal?.id] }); },
  });
}

async function customerRecords(businessId: string) {
  if (isMock) {
    return wait({ items: [
      ...mock.mockCustomers.items.map(({ id, customer }) => ({ id, name: customer.name })),
      ...mockCreatedCustomers.values(),
    ] });
  }
  return { items: await orderfitApi.mobileCustomers(businessId) };
}

export function useCustomers() {
  const b = useBusinessId();
  return useQuery({ queryKey: ['records', 'customers', b], queryFn: () => customerRecords(b) });
}

export function useCreateCustomer() {
  const b = useBusinessId();
  const role = useRole();
  const qc = useQueryClient();
  const queryKey = ['records', 'customers', b];
  return useMutation({
    mutationFn: async (name: string) => {
      if (!canWrite(role)) throw new ApiError('Permission denied', 'CUSTOMER_WRITE_FORBIDDEN', 403);
      const attemptKey = ['customer-create-attempt', b, name];
      const previousKey = qc.getQueryData<string>(attemptKey);
      const key = previousKey ?? newIdempotencyKey();
      qc.setQueryData(attemptKey, key);
      try {
        const customer = isMock
          ? { id: key, name }
          : await orderfitApi.createCustomer(b, { name }, { idempotencyKey: key });
        if (!customer?.id) throw new NetworkError();
        if (isMock) mockCreatedCustomers.set(key, { ...customer, version: 1 });
        await qc.cancelQueries({ queryKey });
        // Logout clears the attempt with the rest of the authenticated cache.
        if (qc.getQueryData(attemptKey) === key) {
          qc.removeQueries({ queryKey: attemptKey, exact: true });
          qc.setQueryData<{ items: MobileCustomerView[] }>(queryKey, (previous) => ({
            items: [...(previous?.items ?? []).filter(({ id }) => id !== customer.id), customer],
          }));
          void qc.invalidateQueries({ queryKey });
        }
        return customer;
      } catch (error) {
        if (!previousKey && error instanceof ApiError && [400, 401, 403, 404, 422, 429].includes(error.status)) {
          qc.removeQueries({ queryKey: attemptKey, exact: true });
        }
        throw error;
      }
    },
  });
}

export type RecordKind = 'customers' | 'payees' | 'offers' | 'audit' | 'members' | 'notifications';
export const useRecords = (kind: RecordKind) => {
  const b = useBusinessId();
  const role = useRole();
  return useQuery({
    queryKey: ['records', kind, b],
    enabled: (isMock || kind === 'customers') && (kind !== 'audit' || canAudit(role)) && (kind !== 'members' || role === 'owner'),
    queryFn: async () => {
      if (kind === 'customers') return customerRecords(b);
      if (!isMock) throw new ApiError('Register unavailable in this release', 'REGISTER_UNAVAILABLE', 0);
      const m = { payees: mock.mockPayees, offers: mock.mockOffers, audit: mock.mockAudit, members: page(mock.mockMembers), notifications: page([]) };
      return wait(m[kind] as { items: readonly Record<string, unknown>[] });
    },
  });
};

export const useReserve = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['constraints', b], enabled: isMock, queryFn: () => wait(page(mock.mockConstraints) as unknown as Awaited<ReturnType<typeof orderfitApi.constraints>>) });
};

/** Poll an async operation until it leaves queued/running. A timeout is not a financial result. */
async function pollOperation(b: string, op: OperationAccepted): Promise<Operation> {
  let cur = await orderfitApi.operation(b, op.operation_id);
  for (let i = 0; i < 40 && (cur.status === 'queued' || cur.status === 'running'); i++) {
    await new Promise((r) => setTimeout(r, 1500));
    cur = await orderfitApi.operation(b, cur.operation_id);
  }
  return cur;
}


/** "12,000" -> "1200000" minor units, by string concatenation (no arithmetic). */
export const takaToMinor = (s: string) => {
  const digits = s.replace(/[^0-9]/g, '').replace(/^0+/, '');
  return digits ? `${digits}00` : '0';
};

/** Save the draft first. Review and confirmation are separate actions on the saved order. */
export function useCreateOrder() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ body, mockCash }: {
      body: MobileCreateOrder;
      mockCash?: { reserveMinor: string; openingMinor: string };
    }): Promise<string> => {
      if (!isMock) {
        // Keep the canonical request's key in the session cache across screen navigation.
        const retryKey = ['order-draft-attempt', b, body];
        const pendingKey = qc.getQueryData<string>(retryKey);
        const key = pendingKey ?? newIdempotencyKey();
        qc.setQueryData(retryKey, key);
        const clearAttempt = () => {
          if (qc.getQueryData(retryKey) === key) qc.removeQueries({ queryKey: retryKey, exact: true });
        };
        try {
          const created = await orderfitApi.createOrder(b, body, { idempotencyKey: key });
          if (!created?.id) throw new NetworkError();
          clearAttempt();
          return created.id;
        } catch (error) {
          if (!pendingKey && error instanceof ApiError && [400, 401, 403, 404, 422, 429].includes(error.status)) {
            clearAttempt();
          }
          throw error;
        }
      }
      if (!mockCash) throw new ApiError('Mock cash values are required', 'INVALID_INPUT', 422);
      const cons = mock.mockConstraints.find((c) => c.is_default);
      if (!cons) throw new ApiError('Default reserve policy missing', 'NO_CONSTRAINTS', 422);
      const id = `demo-${newIdempotencyKey()}`;
      const inputs: DraftInputs = {
        opening_cash_minor: mockCash.openingMinor,
        reserve_minor: mockCash.reserveMinor,
        order_value_minor: body.order_value_minor,
        order_date: body.order_date,
        invoice_date: null,
        delivery_date: body.delivery_date,
        payment_basis: 'order',
        payment_days: body.payment_days ?? null,
        customer_id: body.customer_id,
        constraints_id: cons.id,
        costs: body.supplier_cost
          ? [
              {
                event_id: null,
                cost_key: 'cost-1',
                event_date: body.supplier_cost.event_date,
                amount_minor: body.supplier_cost.amount_minor,
                kind: 'supplier_payment' as const,
                is_deferrable: false,
                incremental: true,
                nonincremental_reason: null,
                invoice_ref: null,
                payee_id: null,
                original_obligation_id: `${id}-cost-1`,
                evidence: [{ document_id: null, content_hash: null, candidate_id: null, confirmed_field_id: null, source_role: 'other' as const, page: null, quote: null, manual_attestation: 'Entered by the signed-in user in the app', override_reason: null }],
              },
            ]
          : [],
      };
      mockOrderBook(b).drafts.set(id, {
        ...mock.mockDeals[3],
        id,
        public_ref: body.public_ref,
        start_date: body.order_date,
        opening_cash_minor: inputs.opening_cash_minor,
        order_value_minor: inputs.order_value_minor,
        costing: body.costing ? JSON.parse(JSON.stringify(body.costing)) : null,
        inputs,
        findings: [],
        allowed_actions: ['review', 'confirm'],
      });
      return id;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: [isMock ? 'deals' : 'orders', b] });
    },
  });
}

export function useReopenOrder(deal: DealView | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ reason, key }: { reason: string; key: string }) => {
      if (!deal?.allowed_actions.includes('reopen_for_review')) throw new Error('Order cannot be reopened');
      if (isMock) {
        mockOrderBook(b).drafts.set(deal.id, { ...deal, status: 'awaiting_confirm', is_stale: false, live_evaluation_id: null, allowed_actions: ['review', 'confirm'] });
        return;
      }
      await orderfitApi.reopen(b, deal.id, { ...orderVersions(deal), reason }, { idempotencyKey: key });
    },
    onSettled: () => { void qc.invalidateQueries({ queryKey: ['deal', b, deal?.id] }); void qc.invalidateQueries({ queryKey: ['deals', b] }); },
  });
}

export function useOrderReview(deal: DealView | undefined) {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['review', b, deal?.id, deal?.version, deal?.financial_revision],
    enabled: !!deal?.allowed_actions.includes('review'),
    queryFn: () => {
      if (!deal) throw new Error('Missing order');
      return isMock ? wait<Review>({ deal_id: deal.id, version: deal.version, input_version: deal.input_version, financial_revision: deal.financial_revision, candidate_snapshot: null, snapshot_hash: 'demo-review', findings: deal.findings, required_field_ids: [] }) : orderfitApi.review(b, deal.id);
    },
  });
}

export function useConfirmEvaluation(deal: DealView | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ review, confirmKey, evaluateKey }: { review: Review; confirmKey: string; evaluateKey: string }) => {
      if (!deal || !review.snapshot_hash || deal.id !== review.deal_id || review.findings.some((f) => f.blocking)) throw new Error('Review incomplete');
      if (isMock) {
        await wait(null);
        const updated = { ...deal, status: 'awaiting_approval', live_evaluation_id: `ev-${deal.id}`, allowed_actions: ['whatif'], findings: [] } as const;
        mockOrderBook(b).drafts.set(deal.id, updated);
        mockOrderBook(b).evaluations.set(deal.id, mock.evaluateDraft(updated));
        return;
      }
      const confirmed = await orderfitApi.confirm(b, deal.id, { ...orderVersions(review), snapshot_hash: review.snapshot_hash, confirmed_field_ids: review.required_field_ids, acknowledged_warning_codes: review.findings.map((f) => f.code) }, { idempotencyKey: confirmKey });
      const operation = await orderfitApi.evaluate(b, deal.id, { ...orderVersions(confirmed), snapshot_id: confirmed.snapshot_id }, { idempotencyKey: evaluateKey });
      const done = await pollOperation(b, operation);
      if (done.status !== 'succeeded' || done.result?.kind !== 'completed') throw new ApiError('Evaluation was not completed', 'EVALUATION_NOT_COMPLETED', 0);
    },
    onSuccess: () => {
      if (isMock) {
        void qc.invalidateQueries({ queryKey: ['messages', b, deal?.id] });
        void qc.invalidateQueries({ queryKey: ['preparation', b, deal?.id] });
      }
    },
    onSettled: () => { void qc.invalidateQueries({ queryKey: ['deal', b, deal?.id] }); void qc.invalidateQueries({ queryKey: ['deals', b] }); void qc.invalidateQueries({ queryKey: ['overview', b] }); },
  });
}

export function useDraftTerms(deal: DealView | undefined, evaluationId: string | undefined, optionKey: string | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ recipient, key }: { recipient: string; key: string }) => {
      if (!deal?.inputs.customer_id || !evaluationId || !optionKey || !canPrepareTerms(deal) || isMock) throw new Error('Draft unavailable');
      const operation = await orderfitApi.draft(b, deal.id, { ...orderVersions(deal), evaluation_id: evaluationId, option_key: optionKey, party_id: deal.inputs.customer_id, party_role: 'customer', recipient, channel: 'email' }, { idempotencyKey: key });
      const result = await pollOperation(b, operation);
      if (result.status !== 'succeeded' || result.result?.kind !== 'completed') throw new ApiError('Draft did not complete', 'DRAFT_NOT_COMPLETED', 0);
    },
    onSettled: () => { void qc.invalidateQueries({ queryKey: ['messages', b, deal?.id] }); void qc.invalidateQueries({ queryKey: ['preparation', b, deal?.id] }); },
  });
}

/** prepare bundle -> password step-up -> approve -> execute (sandbox) -> poll. */
export function useApproveAndSend(deal: DealView | undefined, evaluationId: string | undefined, optionKey: string, messages: readonly PreparedMessage[], strategy: Strategy | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  const commands = useRef<{ scope: string; reviews: Map<string, string>; bundle: string; approve: string; execute: string; bundleView?: BundleView; approvalId?: string; grantId?: string; operation?: OperationAccepted } | null>(null);
  return useMutation({
    mutationFn: async (password: string): Promise<'sent'> => {
      if (!strategy || !deal || !evaluationId || !messages.length) throw new Error('Missing approval evidence');
      if (isMock) {
        if (password.length < 1) throw new ApiError('Password required', 'STEP_UP_REQUIRED', 0);
        await wait(null, 900);
        mockOrderBook(b).dispatches.set(deal.id, new Date().toISOString());
        mockOrderBook(b).drafts.set(deal.id, { ...deal, status: 'awaiting_reply', allowed_actions: ['whatif'] });
        return 'sent';
      }
      const ev = orderVersions(deal);
      const scope = JSON.stringify([b, deal.id, evaluationId, optionKey, ev, messages.map((m) => m.preparation_hash)]);
      if (commands.current?.scope !== scope) commands.current = { scope, reviews: new Map(), bundle: newIdempotencyKey(), approve: newIdempotencyKey(), execute: newIdempotencyKey() };
      const command = commands.current;
      // The "I have checked the terms" tick is the human review attestation for each prepared message.
      for (const m of messages.filter((x) => !x.reviewed)) {
        let key = command.reviews.get(m.preparation_hash);
        if (!key) { key = newIdempotencyKey(); command.reviews.set(m.preparation_hash, key); }
        await orderfitApi.reviewMessage(b, m.identity.message_id, { ...ev, preparation_hash: m.preparation_hash, attestation: 'Terms checked by the approver in the app' }, { idempotencyKey: key });
      }
      const bundle = command.bundleView ??= await orderfitApi.prepareBundle(b, deal.id, {
        ...ev,
        evaluation_id: evaluationId,
        option_key: optionKey,
        kind: 'send_message',
        message_ids: messages.map((m) => m.identity.message_id),
        strategy,
      }, { idempotencyKey: command.bundle });
      const bundleId = bundle.manifest.id;
      if (!command.approvalId) {
        command.grantId ??= (await orderfitApi.stepUp({ business_id: b, bundle_id: bundleId, bundle_hash: bundle.bundle_hash, purpose: 'send_message', password })).grant_id;
        try {
          command.approvalId = (await orderfitApi.approve(b, bundleId, { ...ev, bundle_id: bundleId, bundle_hash: bundle.bundle_hash, decision: 'approved', step_up_grant_id: command.grantId }, { idempotencyKey: command.approve })).id;
        } catch (error) {
          if (!(error instanceof NetworkError) && error instanceof ApiError && error.status < 500) {
            command.grantId = undefined;
            command.approve = newIdempotencyKey();
          }
          throw error;
        }
      }
      const op = command.operation ??= await orderfitApi.execute(b, bundleId, { ...ev, approval_id: command.approvalId, bundle_hash: bundle.bundle_hash }, { idempotencyKey: command.execute });
      const done = await pollOperation(b, op);
      if (done.status !== 'succeeded' || done.result?.kind !== 'completed') throw new ApiError('Execution was not completed', 'EXECUTION_NOT_COMPLETED', 0);
      const run = await orderfitApi.execution(b, done.result.resource_id);
      if (run.status !== 'succeeded' || !run.sandbox) throw new ApiError('Sandbox dispatch was not successful', 'EXECUTION_NOT_COMPLETED', 0);
      return 'sent';
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['deal'] });
      qc.invalidateQueries({ queryKey: ['messages'] });
      qc.invalidateQueries({ queryKey: ['preparation', b, deal?.id] });
      qc.invalidateQueries({ queryKey: ['deals', b] });
    },
  });
}

export type CashEventDraft = { dateIso: string; amountTaka: string; direction: 'in' | 'out'; description: string; key: string };

export function useRecordCashEvent() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (d: CashEventDraft) => {
      if (!isMock) throw new ApiError('Cash event recording unavailable in this release', 'CASH_EVENTS_UNAVAILABLE', 0);
      const event: CashEventInput = {
        deal_id: null, event_date: d.dateIso, amount_minor: takaToMinor(d.amountTaka), direction: d.direction,
        kind: d.direction === 'in' ? 'ar_collection' : 'other', certainty: 'confirmed',
        description: null, invoice_ref: d.description || null, is_deferrable: false, incremental: false, customer_id: null, payee_id: null,
        evidence: { document_id: null, content_hash: null, candidate_id: null, confirmed_field_id: null, source_role: 'baseline', page: null, quote: null, manual_attestation: 'Entered by the signed-in user in the app', override_reason: null },
      };
      const recorded = { id: d.key, version: 1, financial_revision: 1, event, voided_at: null };
      mockRecordedEvents.set(d.key, recorded);
      return wait(recorded);
    },
    onSuccess: (_r, _v) => invalidateCash(qc, b),
  });
}
const invalidateCash = (qc: QueryClient, b: string) => {
  qc.invalidateQueries({ queryKey: ['cash-events', b] });
  qc.invalidateQueries({ queryKey: ['cashflow', b] });
  qc.invalidateQueries({ queryKey: ['overview', b] });
};

/* ---- Order fitting (fixed advance + corrective actions) ----
 * The engine runs in the mock server (src/lib/mock/order-fitting.ts). The backend has no
 * fitting endpoint yet, so live mode reports the feature as unavailable instead of
 * computing anything in the app. Fitting and previewing never change business records. */
export type { AdvancePolicy, Approval, EngineFlow, FitAction, FitResult, FitSearch, FitState, MissingInfo, Recommendation } from '@/lib/mock/order-fitting';
export type { StoredPolicy } from '@/lib/mock/policy-store';
export const orderFittingAvailable = isMock;
export const approvalOf = fitEngine.approvalOf;
/** Input parsing and labels for the fitting form (no money). */
export const fitInput = { parsePercent: fitEngine.parsePercent, formatBps: fitEngine.formatBps, dateOfDay: fitEngine.dateOfDay, advanceDay: fitEngine.BASELINE_ADVANCE_DAY, policyCapBps: fitEngine.policyCapBps };

/** Engine split of the order value for the form preview; null when the engine is unavailable. */
export function quoteFit(orderMinor: string | null | undefined, advanceBps: number) {
  return isMock && orderMinor && /^\d+$/.test(orderMinor) ? fitEngine.quoteTerms(orderMinor, advanceBps) : null;
}

/** Engine difference of two amounts (fitted − original lowest cash); null when the engine is unavailable. */
export const cashDifference = (a: string | undefined, b: string | undefined) => (isMock && a && b && /^-?\d+$/.test(a) && /^-?\d+$/.test(b) ? fitEngine.differenceMinor(a, b) : null);

/** True when a fitting result was computed from the order's current inputs. */
export const fitCurrent = (result: FitResult | null | undefined, deal: DealView | undefined, evaluation: EvaluationResultV1 | undefined) =>
  !!result && !!deal && !!evaluation && !deal.is_stale && !evaluation.is_stale && result.dealId === deal.id && result.evaluationId === evaluation.id
  && result.basis.dealVersion === deal.version && result.basis.inputVersion === deal.input_version && result.basis.financialRevision === deal.financial_revision;

function mockFitInput(deal: DealView | undefined, evaluation: EvaluationResultV1 | undefined) {
  if (!isMock) throw new ApiError('Order fitting needs the server engine', 'FITTING_UNAVAILABLE', 0);
  if (!deal || !evaluation || deal.is_stale || evaluation.is_stale || deal.live_evaluation_id !== evaluation.id) throw new ApiError('Order inputs changed', 'STALE_INPUTS', 409);
  // Same cash data the order's existing evaluation uses (see useSeries), plus its demo open items.
  const fixture = evaluation.id === 'ev-a104';
  const built = fitEngine.engineInputFor({
    deal,
    evaluation,
    businessEvents: fixture ? [...mockRecordedEvents.values(), ...mock.mockCashEvents.items] : [],
    comparison: (fixture ? mock.mockSeriesFor('as_is', 'base') : mock.draftSeries(deal)).points,
    source: mock.mockFittingData[deal.id] ?? null,
    names: {
      customers: Object.fromEntries([
        ...mock.mockCustomers.items.map((c) => [c.id, c.customer.name]),
        ...Array.from(mockCreatedCustomers.values(), (c) => [c.id, c.name]),
      ]),
      payees: Object.fromEntries(mock.mockPayees.items.map((p) => [p.id, p.payee.name])),
    },
  });
  if (!built.ok) throw new ApiError(`Missing ${built.missing.join(', ')}`, 'MISSING_FINANCIAL_DATA', 422);
  return built.input;
}

export function useMockApparelPreview(deal: DealView, evaluation: EvaluationResultV1) {
  const businessId = useBusinessId();
  const role = useRole();
  return useMutation({
    mutationFn: async (scenario: Scenario) => {
      if (!canPrepare(role) || !deal.allowed_actions.includes('whatif'))
        throw new Error('Your role cannot run a What-If for this order.');
      const stored = mockOrderBook(businessId).drafts.get(deal.id);
      const current = stored ?? mock.mockDeals.find((fixture) => fixture.id === deal.id);
      if (!current) throw new Error('Order not found in the active business.');
      return mockApparelPreview(mockFitInput(current, evaluation), stored?.costing, current.public_ref, scenario);
    },
  });
}

/* ---- Business advance policy (business level; mock server storage until the profile contract has it) ---- */
export const canManagePolicy = canManageCash;
export const useAdvancePolicy = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['advance-policy', b], enabled: isMock, queryFn: (): Promise<StoredPolicy> => readPolicy(b) });
};
export function useSaveAdvancePolicy() {
  const b = useBusinessId();
  const role = useRole();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ policy, expectedVersion }: { policy: AdvancePolicy; expectedVersion: number }) => {
      if (!isMock) throw new ApiError('Advance policy needs the server', 'POLICY_UNAVAILABLE', 0);
      if (!canManagePolicy(role)) throw new ApiError('Not allowed', 'FORBIDDEN', 403);
      if (policy.kind === 'unspecified') throw new ApiError('Choose a policy', 'INVALID_POLICY', 422);
      try {
        return await writePolicy(b, policy, expectedVersion);
      } catch {
        throw new ApiError('Policy changed', 'VERSION_CONFLICT', 409);
      }
    },
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ['advance-policy', b] }); void qc.invalidateQueries({ queryKey: ['fit-recommend', b] }); },
  });
}
/** Sign-up (mock) records the chosen policy for the business it joins. */
export const saveSignupPolicy = async (email: string, policy: AdvancePolicy) => {
  if (!isMock || policy.kind === 'unspecified') return;
  const businessId = `demo:${email.trim().toLowerCase()}`;
  await writePolicy(businessId, policy, (await readPolicy(businessId)).version);
};

/** Policy-aware recommended terms for the order, generated when the screen opens. */
export function useRecommendedTerms(deal: DealView | undefined, evaluation: EvaluationResultV1 | undefined, stored: StoredPolicy | undefined) {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['fit-recommend', b, deal?.id, deal?.version, deal?.financial_revision, evaluation?.id, stored?.version, JSON.stringify(stored?.policy)],
    enabled: isMock && !!deal && !!evaluation && !!stored,
    queryFn: async (): Promise<Recommendation> => {
      const input = mockFitInput(deal, evaluation);
      await wait(null, 100);
      return fitEngine.recommendTerms(input, stored!.policy);
    },
  });
}

export function useFitOrder(deal: DealView | undefined, evaluation: EvaluationResultV1 | undefined) {
  const b = useBusinessId();
  return useMutation({
    mutationFn: async (advanceBps: number): Promise<FitSearch> => {
      const input = mockFitInput(deal, evaluation);
      // The saved business policy is enforced by the server, not only by the form.
      if (advanceBps > fitEngine.policyCapBps((await readPolicy(b)).policy)) throw new ApiError('Above the business advance policy', 'ABOVE_POLICY', 422);
      await wait(null, 150);
      return fitEngine.fitOrder(input, advanceBps);
    },
  });
}

/** The demo engine's exact payment-only reassessment, with no proposed supplier actions. */
export function previewMockPaymentPlan(deal: DealView, evaluation: EvaluationResultV1, advanceBps: number): FitResult {
  const outcome = fitEngine.evaluatePlan(mockFitInput(deal, evaluation), advanceBps, []);
  if (!outcome.ok) throw new ApiError('Invalid plan', outcome.error, 422);
  return outcome.result;
}

/** Re-simulates the user's selection of proposed actions. */
export function useEvaluateFitPlan(deal: DealView | undefined, evaluation: EvaluationResultV1 | undefined) {
  const b = useBusinessId();
  return useMutation({
    mutationFn: async ({ advanceBps, actions }: { advanceBps: number; actions: readonly FitAction[] }): Promise<FitResult> => {
      if (advanceBps > fitEngine.policyCapBps((await readPolicy(b)).policy)) throw new ApiError('Above the business advance policy', 'ABOVE_POLICY', 422);
      const outcome = fitEngine.evaluatePlan(mockFitInput(deal, evaluation), advanceBps, actions);
      if (!outcome.ok) throw new ApiError('Invalid plan', outcome.error, 422);
      return wait(outcome.result, 100);
    },
  });
}

/** Unsaved fitted plan shown under Cash check → New terms. Session cache only (cleared on sign-out). */
/** Where a previewed plan came from, so Payment Terms can reopen it exactly as it was. */
export type FitOrigin = { kind: 'rec' } | { kind: 'custom'; search: FitSearch } | { kind: 'saved' };
export type FitPreview = { result: FitResult; at: number; origin: FitOrigin };
export function useFitPreview(dealId: string) {
  const b = useBusinessId();
  const qc = useQueryClient();
  const queryKey = ['fit-preview', b, dealId];
  const q = useQuery({ queryKey, queryFn: async (): Promise<FitPreview | null> => null, initialData: null, staleTime: Infinity, gcTime: Infinity });
  return {
    preview: q.data,
    show: (result: FitResult, origin: FitOrigin) => { const next: FitPreview = { result, at: Date.now(), origin }; qc.setQueryData(queryKey, next); },
    clear: () => { qc.setQueryData(queryKey, null); },
  };
}

/** A saved plan is a proposal kept apart from the order: no invoice, bill or term changes. */
const mockSavedPlans = new Map<string, FitResult>();
export function useSavedFitPlan(dealId: string) {
  const b = useBusinessId();
  return useQuery({ queryKey: ['fit-saved', b, dealId], queryFn: () => (isMock ? wait(mockSavedPlans.get(dealId) ?? null, 100) : Promise.resolve(null)) });
}

export function useSaveFitPlan(deal: DealView | undefined, evaluation: EvaluationResultV1 | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (command: { kind: 'save'; result: FitResult } | { kind: 'remove' }) => {
      if (!isMock) throw new ApiError('Saving a fitting plan needs the server', 'FITTING_UNAVAILABLE', 0);
      if (!deal?.allowed_actions.includes('whatif')) throw new ApiError('Order cannot take new terms', 'NOT_ALLOWED', 409);
      if (command.kind === 'remove') { mockSavedPlans.delete(deal.id); return wait(null); }
      if (!fitCurrent(command.result, deal, evaluation)) throw new ApiError('Order inputs changed', 'STALE_INPUTS', 409);
      mockSavedPlans.set(deal.id, command.result);
      return wait(null);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['fit-saved', b, deal?.id] }),
  });
}

/* ---- Plan / Applink (through the OrderFit backend only) ---- */
let mockSub: SubscriptionView = mock.mockSubscription;

export function useSubscription() {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['subscription', b],
    queryFn: ({ signal }) => isMock ? wait(mockSub) : applinkApi.subscription(b, signal),
    refetchInterval: ({ state }) => {
      if (isMock || !state.data) return false;
      if (['INITIAL', 'REG_PENDING', 'CANCEL_PENDING'].includes(state.data.state)) return 3000;
      return ['REGISTERED', 'TRIAL', 'TEMPORARY_BLOCKED'].includes(state.data.state) ? 15000 : false;
    },
  });
}

export function useVerifyExistingSubscription() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (v: { msisdn: string; key: string }) => {
      if (!isMock) return applinkApi.verifyExistingSubscription(b, v.msisdn, v.key);
      const digits = v.msisdn.replace(/\D/g, '');
      const head = digits.slice(0, 5);
      const tail = digits.slice(-3);
      mockSub = {
        ...mock.mockLinkedSubscription,
        msisdn_display: `${head}•••••${tail}`,
        plan: { name: 'OrderFit Pro', amount_bdt: '1.39', frequency: 'daily' },
        signup_available: false,
        signup_terms: null,
        otp_attempt: null,
      };
      return wait(mockSub);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['subscription', b] }),
  });
}
export function useRequestLinkOtp() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (v: { msisdn: string; termsVersion: string; key: string }) => {
      if (!isMock) return applinkApi.requestSubscriptionOtp(b, v.msisdn, v.termsVersion, v.key);
      const attempt = { attempt_id: 'att-1', expires_at: new Date(Date.now() + 300_000).toISOString(), status: 'READY' as const };
      mockSub = { ...mockSub, state: 'INITIAL', otp_attempt: attempt };
      return wait(attempt);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['subscription', b] }),
  });
}
export function useVerifyLinkOtp() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    gcTime: 0,
    mutationFn: async (v: { attemptId: string; otp: string; key: string }) => {
      if (!isMock) return applinkApi.verifySubscriptionOtp(b, v.attemptId, v.otp, v.key);
      if (v.otp.length < 6) throw new ApiError('Invalid code', 'OTP_INVALID', 0);
      mockSub = mock.mockLinkedSubscription;
      return wait(mockSub);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['subscription', b] }),
  });
}
/**
 * Send one SMS alert. The idempotency key is kept for the same business and message, so a
 * second press after an unclear result asks the backend about the same command instead of
 * sending a new SMS. A different message gets a new key.
 */
export function useSendSmsAlert() {
  const b = useBusinessId();
  const command = useRef<{ business: string; message: string; key: string } | null>(null);
  return useMutation<SmsAlertResult, Error, string>({
    mutationFn: async (message: string) => {
      if (isMock) throw new Error('SMS is not available in mock mode');
      if (command.current?.business !== b || command.current.message !== message) {
        command.current = { business: b, message, key: newIdempotencyKey() };
      }
      return applinkApi.sendSmsAlert(b, message, command.current.key);
    },
  });
}
export function useUnsubscribe() {
  const b = useBusinessId();
  const qc = useQueryClient();
  const command = useRef<{ business: string; key: string } | null>(null);
  return useMutation({
    mutationFn: async () => {
      if (!isMock) {
        if (command.current?.business !== b) {
          command.current = { business: b, key: newIdempotencyKey() };
        }
        return applinkApi.unsubscribe(b, command.current.key);
      }
      mockSub = { ...mock.mockSubscription, state: 'UNREGISTERED' };
      return wait(mockSub);
    },
    onSuccess: () => {
      command.current = null;
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['subscription', b] }),
  });
}
