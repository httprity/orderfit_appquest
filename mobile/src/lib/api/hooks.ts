import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';

import { applinkApi, type ChargeView, type SubscriptionView } from '@/lib/api/applink';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { orderfitApi } from '@/lib/api/orderfit';
import type { BundleView, DealView, EvaluationResultV1, Operation, PreparedMessage, Series } from '@/lib/api/generated-api';
import { useSession } from '@/lib/auth/session';
import { config } from '@/lib/config';
import * as mock from '@/lib/mock/data';

const isMock = config.dataMode === 'mock';
const wait = <T,>(v: T, ms = 350) => new Promise<T>((r) => setTimeout(() => r(v), ms));
const page = <T,>(items: T[]) => ({ items, next_cursor: null });

export type Role = 'viewer' | 'auditor' | 'commercial_lead' | 'risk_officer' | 'owner';

/** Business id for the signed-in session (mock id in mock mode). */
export function useBusinessId(): string {
  const { state } = useSession();
  return (state.status === 'signed-in' && state.businessId) || mock.mockSession.businessId;
}

export function useRole(): Role {
  const b = useBusinessId();
  const { state } = useSession();
  const q = useQuery({
    queryKey: ['members', b],
    queryFn: () => (isMock ? wait(page(mock.mockMembers)) : orderfitApi.members(b)),
  });
  if (state.status !== 'signed-in') return 'viewer';
  return (q.data?.items.find((m) => m.email === state.email)?.role as Role | undefined) ?? 'viewer';
}

export const canWrite = (role: Role) => role === 'owner' || role === 'commercial_lead';
export const canApprove = (role: Role) => role === 'owner' || role === 'risk_officer';

export const useOverview = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['overview', b], queryFn: () => (isMock ? wait(mock.mockOverview) : orderfitApi.overview(b)) });
};

export const useDeals = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['deals', b], queryFn: () => (isMock ? wait(page(mock.mockDeals)) : orderfitApi.deals(b)) });
};

export const useDeal = (id: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['deal', b, id],
    queryFn: () => (isMock ? wait(mock.mockDeals.find((d) => d.id === id) ?? mock.mockDeals[0]) : orderfitApi.deal(b, id)),
  });
};

export const useEvaluation = (evaluationId: string | null | undefined, dealId: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['evaluation', b, evaluationId],
    enabled: !!evaluationId,
    queryFn: (): Promise<EvaluationResultV1> => (isMock ? wait(mock.mockEvaluation(dealId)) : orderfitApi.evaluation(b, evaluationId as string)),
  });
};

export const useSeries = (evaluationId: string | null | undefined, optionKey: string, scenario: 'base' | 'downside' | 'severe' = 'base') => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['series', b, evaluationId, optionKey, scenario],
    enabled: !!evaluationId,
    queryFn: (): Promise<Series> => (isMock ? wait(mock.mockSeriesFor(optionKey, scenario), 150) : orderfitApi.series(b, evaluationId as string, optionKey, scenario)),
  });
};

export const useCashFlow = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['cashflow', b], queryFn: (): Promise<Series> => (isMock ? wait(mock.mockCashFlow) : orderfitApi.cashFlow(b)) });
};

export const useCashEvents = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['cash-events', b], queryFn: () => (isMock ? wait(mock.mockCashEvents) : orderfitApi.cashEvents(b)) });
};

export const useMessages = (dealId: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['messages', b, dealId],
    queryFn: () => (isMock ? wait(page<PreparedMessage>(mock.mockMessages.filter((m) => m.identity.deal_id === dealId))) : orderfitApi.messages(b, dealId)),
  });
};

export type RecordKind = 'customers' | 'payees' | 'offers' | 'audit' | 'members' | 'notifications';
export const useRecords = (kind: RecordKind) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['records', kind, b],
    queryFn: async () => {
      if (isMock) {
        const m = { customers: mock.mockCustomers, payees: mock.mockPayees, offers: mock.mockOffers, audit: mock.mockAudit, members: page(mock.mockMembers), notifications: page([]) };
        return wait(m[kind] as { items: readonly Record<string, unknown>[] });
      }
      return (await orderfitApi[kind](b)) as unknown as { items: readonly Record<string, unknown>[] };
    },
  });
};

export const useReserve = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['constraints', b], queryFn: () => (isMock ? wait(page(mock.mockConstraints) as unknown as Awaited<ReturnType<typeof orderfitApi.constraints>>) : orderfitApi.constraints(b)) });
};

/** Poll an async operation until it leaves queued/running. A timeout is not a financial result. */
async function pollOperation(b: string, op: Operation): Promise<Operation> {
  let cur = op;
  for (let i = 0; i < 40 && (cur.status === 'queued' || cur.status === 'running'); i++) {
    await new Promise((r) => setTimeout(r, 1500));
    cur = await orderfitApi.operation(b, cur.operation_id);
  }
  return cur;
}

export type OrderDraft = { ref: string; customerId: string | null; orderValueTaka: string; paymentDays: string; costTaka: string; costDay: string; orderDay: string };

/** "12,000" -> "1200000" minor units, by string concatenation (no arithmetic). */
export const takaToMinor = (s: string) => `${s.replace(/[^0-9]/g, '') || '0'}00`;

/**
 * Create -> write inputs -> review -> confirm -> evaluate -> poll. All numbers and dates are
 * sent as entered; the server evaluates. Day offsets are resolved to dates by the caller.
 */
export function useCreateOrder() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (d: OrderDraft & { startDate: string; costDate: string; reserveMinor: string; openingMinor: string }): Promise<string> => {
      if (isMock) return wait('deal-a104', 900);
      const cons = (await orderfitApi.constraints(b)).items[0];
      let deal = await orderfitApi.createDeal(b, { public_ref: d.ref, start_date: d.startDate, constraints_id: cons.id, customer_id: d.customerId });
      const v = (x: DealView) => ({ expected_version: x.version, expected_input_version: x.input_version, expected_financial_revision: x.financial_revision });
      deal = await orderfitApi.writeDeal(b, deal.id, {
        ...v(deal),
        inputs: {
          opening_cash_minor: d.openingMinor,
          reserve_minor: d.reserveMinor,
          order_value_minor: takaToMinor(d.orderValueTaka),
          order_date: d.startDate,
          invoice_date: null,
          delivery_date: null,
          payment_basis: 'invoice',
          payment_days: Number(d.paymentDays) || null,
          customer_id: d.customerId,
          constraints_id: cons.id,
          costs: d.costTaka.trim()
            ? [
                {
                  event_id: null,
                  cost_key: 'cost-1',
                  event_date: d.costDate,
                  amount_minor: takaToMinor(d.costTaka),
                  kind: 'supplier_payment' as const,
                  is_deferrable: false,
                  incremental: true,
                  nonincremental_reason: null,
                  invoice_ref: null,
                  payee_id: null,
                  original_obligation_id: `${d.ref}-cost-1`,
                  evidence: [{ document_id: null, content_hash: null, candidate_id: null, confirmed_field_id: null, source_role: 'other' as const, page: null, quote: null, manual_attestation: 'Entered by the signed-in user in the app', override_reason: null }],
                },
              ]
            : [],
        },
      });
      const review = await orderfitApi.review(b, deal.id);
      const snap = review as unknown as { snapshot_id: string; snapshot_hash: string };
      const conf = await orderfitApi.confirm(b, deal.id, { ...v(deal), snapshot_hash: snap.snapshot_hash, confirmed_field_ids: [], acknowledged_warning_codes: [] });
      const op = await orderfitApi.evaluate(b, deal.id, { expected_version: conf.version, expected_input_version: conf.input_version, expected_financial_revision: conf.financial_revision, snapshot_id: conf.snapshot_id });
      const done = await pollOperation(b, op as Operation);
      if (done.status !== 'succeeded') throw new ApiError(`Evaluation ${done.status}`, 'EVALUATION_NOT_COMPLETED', 0);
      return deal.id;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['deals', b] }),
  });
}

/** prepare bundle -> password step-up -> approve -> execute (sandbox) -> poll. */
export function useApproveAndSend(deal: DealView | undefined, evaluationId: string | undefined, optionKey: string, messages: readonly PreparedMessage[]) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (password: string): Promise<'sent'> => {
      if (isMock) {
        if (password.length < 1) throw new ApiError('Password required', 'STEP_UP_REQUIRED', 0);
        return wait('sent', 900);
      }
      if (!deal || !evaluationId) throw new Error('missing deal');
      const ev = { expected_version: deal.version, expected_input_version: deal.input_version, expected_financial_revision: deal.financial_revision };
      // The "I have checked the terms" tick is the human review attestation for each prepared message.
      for (const m of messages.filter((x) => !x.reviewed)) {
        await orderfitApi.reviewMessage(b, m.identity.message_id, { ...ev, preparation_hash: m.preparation_hash, attestation: 'Terms checked by the approver in the app' });
      }
      const bundle: BundleView = await orderfitApi.prepareBundle(b, deal.id, {
        ...ev,
        evaluation_id: evaluationId,
        option_key: optionKey,
        kind: 'send_message',
        message_ids: messages.map((m) => m.identity.message_id),
        strategy: 'conservative' as never,
      });
      const bundleId = (bundle.manifest as unknown as { bundle_id: string }).bundle_id;
      const grant = await orderfitApi.stepUp({ business_id: b, bundle_id: bundleId, bundle_hash: bundle.bundle_hash, purpose: 'send_message', password });
      const approval = (await orderfitApi.approve(b, bundleId, { ...ev, bundle_id: bundleId, bundle_hash: bundle.bundle_hash, decision: 'approved', step_up_grant_id: grant.grant_id })) as unknown as { approval_id: string };
      const op = await orderfitApi.execute(b, bundleId, { ...ev, approval_id: approval.approval_id, bundle_hash: bundle.bundle_hash });
      const done = await pollOperation(b, op as Operation);
      if (done.status !== 'succeeded') throw new ApiError(`Execution ${done.status}`, 'EXECUTION_NOT_COMPLETED', 0);
      return 'sent';
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['deal'] });
      qc.invalidateQueries({ queryKey: ['messages'] });
      qc.invalidateQueries({ queryKey: ['deals', b] });
    },
  });
}

export type CashEventDraft = { dateIso: string; amountTaka: string; direction: 'in' | 'out'; kind: string; description: string };

export function useRecordCashEvent() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (d: CashEventDraft) => {
      if (isMock) return wait('ok');
      const flow = await orderfitApi.cashFlow(b);
      void flow;
      return orderfitApi.createCashEvent(b, {
        expected_financial_revision: 0,
        event: { event_date: d.dateIso, amount_minor: takaToMinor(d.amountTaka), direction: d.direction, kind: d.kind, certainty: 'confirmed', description: d.description } as never,
      });
    },
    onSuccess: (_r, _v) => invalidateCash(qc, b),
  });
}
const invalidateCash = (qc: QueryClient, b: string) => {
  qc.invalidateQueries({ queryKey: ['cash-events', b] });
  qc.invalidateQueries({ queryKey: ['cashflow', b] });
  qc.invalidateQueries({ queryKey: ['overview', b] });
};

/* ---- Plan / Applink (through the OrderFit backend only) ---- */
let mockSub: SubscriptionView = mock.mockSubscription;
let mockChargeState: ChargeView['state'] = 'PENDING_OTP';

export const useSubscription = () =>
  useQuery({ queryKey: ['subscription'], queryFn: () => (isMock ? wait(mockSub) : applinkApi.subscription()) });

export function useRequestLinkOtp() {
  return useMutation({
    mutationFn: (v: { msisdn: string; consent: string }) =>
      isMock ? wait({ attempt_id: 'att-1', expires_at: '' }) : applinkApi.requestSubscriptionOtp(v.msisdn, v.consent, { idempotencyKey: newIdempotencyKey() }),
  });
}
export function useVerifyLinkOtp() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (v: { attemptId: string; otp: string }) => {
      if (isMock) {
        if (v.otp.length < 6) throw new ApiError('Invalid code', 'OTP_INVALID', 0);
        mockSub = mock.mockLinkedSubscription;
        return wait(mockSub);
      }
      return applinkApi.verifySubscriptionOtp(v.attemptId, v.otp);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['subscription'] }),
  });
}
export function useUnsubscribe() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      if (isMock) {
        mockSub = mock.mockSubscription;
        return wait(mockSub);
      }
      return applinkApi.unsubscribe();
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['subscription'] }),
  });
}
export const useStartCharge = () =>
  useMutation({
    mutationFn: async () => {
      if (isMock) {
        mockChargeState = 'PENDING_OTP';
        return wait(mock.mockCharge('PENDING_OTP'));
      }
      return applinkApi.startCharge('plan');
    },
  });
export const useConfirmCharge = () =>
  useMutation({
    mutationFn: async (v: { chargeId: string; otp: string }) => {
      if (isMock) {
        mockChargeState = v.otp.length >= 6 ? 'PAID' : 'FAILED';
        return wait(mock.mockCharge(mockChargeState));
      }
      return applinkApi.confirmCharge(v.chargeId, v.otp);
    },
  });
