import { useRef } from 'react';
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';

import { applinkApi, type ChargeView, type SubscriptionView } from '@/lib/api/applink';
import { ApiError, NetworkError, newIdempotencyKey } from '@/lib/api/client';
import { orderfitApi } from '@/lib/api/orderfit';
import type { BundleView, CashEventInput, CashEventView, DealView, DraftInputs, EvaluationResultV1, ExpectedVersions, Review, SnapshotConfirmed, Operation, OperationAccepted, PreparationState, PreparedMessage, ReplyDecision, Series, Strategy } from '@/lib/api/generated-api';
import { useSession } from '@/lib/auth/session';
import { config } from '@/lib/config';
import * as mock from '@/lib/mock/data';

const isMock = config.dataMode === 'mock';
const wait = <T,>(v: T, ms = 350) => new Promise<T>((r) => setTimeout(() => r(v), ms));
const page = <T,>(items: T[]) => ({ items, next_cursor: null });
const mockDrafts = new Map<string, DealView>();
const mockRecordedEvents = new Map<string, CashEventView>();
const mockDispatches = new Map<string, string>();
const mockResults = new Map<string, EvaluationResultV1>();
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

export const canWrite = (role: Role) => role === 'owner' || role === 'commercial_lead';
export const canManageCash = (role: Role) => role === 'owner' || role === 'risk_officer';
export const canPrepare = (role: Role) => canWrite(role) || role === 'risk_officer';
export const canAudit = (role: Role) => canManageCash(role) || role === 'auditor';
export const canApprove = (role: Role) => role === 'owner' || role === 'risk_officer';

export function canPrepareTerms(deal: DealView | undefined) {
  return !!deal?.live_evaluation_id && ['awaiting_approval', 'awaiting_reply'].includes(deal.status) && !deal.is_stale && !deal.findings.some((f) => f.blocking);
}

export function demoAdvanceTerms(evaluationId: string | undefined, optionKey: string | undefined) {
  if (!isMock || evaluationId !== 'ev-a104') return undefined;
  return optionKey === 'dep_40' || optionKey === 'dep_40_day8' ? mock.mockAdvanceTerms[optionKey] : undefined;
}

export const useOverview = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['overview', b], queryFn: () => (isMock ? wait(mock.mockOverview) : orderfitApi.overview(b)) });
};

export const useDeals = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['deals', b], queryFn: () => (isMock ? wait(page([...mockDrafts.values(), ...mock.mockDeals.filter((d) => !mockDrafts.has(d.id))])) : orderfitApi.deals(b)) });
};

export const useDeal = (id: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['deal', b, id],
    queryFn: () => (isMock ? wait(mockDrafts.get(id) ?? mock.mockDeals.find((d) => d.id === id)).then((d) => { if (!d) throw new ApiError('Order not found', 'NOT_FOUND', 404); return d; }) : orderfitApi.deal(b, id)),
  });
};

export const useEvaluation = (evaluationId: string | null | undefined, dealId: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['evaluation', b, evaluationId],
    enabled: !!evaluationId,
    queryFn: (): Promise<EvaluationResultV1> => (isMock ? wait(mockResults.get(dealId) ?? (dealId === 'deal-a104' ? mock.mockEvaluation(dealId) : mock.evaluateDraft(mock.mockDeals.find((d) => d.id === dealId)!))) : orderfitApi.evaluation(b, evaluationId as string)),
  });
};

export const useSeries = (evaluationId: string | null | undefined, optionKey: string, scenario: 'base' | 'downside' | 'severe' = 'base') => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['series', b, evaluationId, optionKey, scenario],
    enabled: !!evaluationId,
    queryFn: (): Promise<Series> => (isMock ? wait(evaluationId === 'ev-a104' ? mock.mockSeriesFor(optionKey, scenario) : mock.draftSeries((mockDrafts.get(evaluationId!.slice(3)) ?? mock.mockDeals.find((d) => d.id === evaluationId!.slice(3)))!), 150) : orderfitApi.series(b, evaluationId as string, optionKey, scenario)),
  });
};

export const useCashFlow = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['cashflow', b], queryFn: (): Promise<Series> => (isMock ? wait(mock.mockCashFlow) : orderfitApi.cashFlow(b)) });
};

export const useCashEvents = () => {
  const b = useBusinessId();
  return useQuery({ queryKey: ['cash-events', b], queryFn: () => (isMock ? wait(page([...mockRecordedEvents.values(), ...mock.mockCashEvents.items])) : orderfitApi.cashEvents(b)) });
};

export const useMessages = (dealId: string) => {
  const b = useBusinessId();
  return useQuery({
    queryKey: ['messages', b, dealId],
    queryFn: () => (isMock ? wait(page<PreparedMessage>(mock.mockMessages.filter((m) => m.identity.deal_id === dealId))) : orderfitApi.messages(b, dealId)),
  });
};

export function usePreparation(id: string) {
  const b = useBusinessId();
  return useQuery({ queryKey: ['preparation', b, id], queryFn: () => isMock
    ? wait<PreparationState>({ deal_id: id, messages: mock.mockMessages.filter((m) => m.identity.deal_id === id), replies: [], acceptances: [], forks: [], operations: [], has_more: false })
    : orderfitApi.preparation(b, id),
  });
}

export function useMockDispatch(id: string) {
  const q = usePreparation(id);
  return q.isSuccess && isMock ? mockDispatches.get(id) : undefined;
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

export type RecordKind = 'customers' | 'payees' | 'offers' | 'audit' | 'members' | 'notifications';
export const useRecords = (kind: RecordKind) => {
  const b = useBusinessId();
  const role = useRole();
  return useQuery({
    queryKey: ['records', kind, b],
    enabled: (kind !== 'audit' || canAudit(role)) && (kind !== 'members' || role === 'owner'),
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
async function pollOperation(b: string, op: OperationAccepted): Promise<Operation> {
  let cur = await orderfitApi.operation(b, op.operation_id);
  for (let i = 0; i < 40 && (cur.status === 'queued' || cur.status === 'running'); i++) {
    await new Promise((r) => setTimeout(r, 1500));
    cur = await orderfitApi.operation(b, cur.operation_id);
  }
  return cur;
}

export type OrderDraft = { ref: string; customerId: string | null; orderValueTaka: string; paymentDays: string; costTaka: string; costDate: string; startDate: string; deliveryDate: string };

/** "12,000" -> "1200000" minor units, by string concatenation (no arithmetic). */
export const takaToMinor = (s: string) => `${s.replace(/[^0-9]/g, '') || '0'}00`;

/** Save the draft first. Review and confirmation are separate actions on the saved order. */
export function useCreateOrder() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (d: OrderDraft & { reserveMinor: string; openingMinor: string; key: string }): Promise<string> => {
      const cons = isMock ? mock.mockConstraints.find((c) => c.is_default) : (await orderfitApi.constraints(b)).items.find((c) => c.is_default);
      if (!cons) throw new ApiError('Default reserve policy missing', 'NO_CONSTRAINTS', 422);
      const created = isMock ? null : await orderfitApi.createDeal(b, { public_ref: d.ref, start_date: d.startDate, constraints_id: cons.id, customer_id: d.customerId }, { idempotencyKey: d.key });
      const id = created?.id ?? `demo-${d.key}`;
      const inputs: DraftInputs = {
          opening_cash_minor: d.openingMinor,
          reserve_minor: d.reserveMinor,
          order_value_minor: takaToMinor(d.orderValueTaka),
          order_date: d.startDate,
          invoice_date: null,
          delivery_date: d.deliveryDate,
          payment_basis: 'order',
          payment_days: parseInt(d.paymentDays, 10),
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
                  original_obligation_id: `${id}-cost-1`,
                  evidence: [{ document_id: null, content_hash: null, candidate_id: null, confirmed_field_id: null, source_role: 'other' as const, page: null, quote: null, manual_attestation: 'Entered by the signed-in user in the app', override_reason: null }],
                },
              ]
            : [],
      };
      if (created) {
        await orderfitApi.writeDeal(b, id, { ...orderVersions(created), inputs }, { idempotencyKey: d.key.replace(/^./, (c) => c === '0' ? '1' : '0') });
      } else {
        mockDrafts.set(id, { ...mock.mockDeals[3], id, public_ref: d.ref, start_date: d.startDate, opening_cash_minor: inputs.opening_cash_minor, order_value_minor: inputs.order_value_minor, inputs, findings: [], allowed_actions: ['review', 'confirm'] });
      }
      return id;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['deals', b] }),
  });
}

export function useReopenOrder(deal: DealView | undefined) {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ reason, key }: { reason: string; key: string }) => {
      if (!deal?.allowed_actions.includes('reopen_for_review')) throw new Error('Order cannot be reopened');
      if (isMock) {
        mockDrafts.set(deal.id, { ...deal, status: 'awaiting_confirm', is_stale: false, live_evaluation_id: null, allowed_actions: ['review', 'confirm'] });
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
        mockDrafts.set(deal.id, updated);
        mockResults.set(deal.id, mock.evaluateDraft(updated));
        return;
      }
      const confirmed = await orderfitApi.confirm(b, deal.id, { ...orderVersions(review), snapshot_hash: review.snapshot_hash, confirmed_field_ids: review.required_field_ids, acknowledged_warning_codes: review.findings.map((f) => f.code) }, { idempotencyKey: confirmKey });
      const operation = await orderfitApi.evaluate(b, deal.id, { ...orderVersions(confirmed), snapshot_id: confirmed.snapshot_id }, { idempotencyKey: evaluateKey });
      const done = await pollOperation(b, operation);
      if (done.status !== 'succeeded' || done.result?.kind !== 'completed') throw new ApiError('Evaluation was not completed', 'EVALUATION_NOT_COMPLETED', 0);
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
        mockDispatches.set(deal.id, new Date().toISOString());
        mockDrafts.set(deal.id, { ...deal, status: 'awaiting_reply', allowed_actions: ['whatif'] });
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
  const command = useRef<{ key: string; revision: number } | null>(null);
  return useMutation({
    mutationFn: async (d: CashEventDraft) => {
      const event: CashEventInput = {
        deal_id: null, event_date: d.dateIso, amount_minor: takaToMinor(d.amountTaka), direction: d.direction,
        kind: d.direction === 'in' ? 'ar_collection' : 'other', certainty: 'confirmed',
        description: null, invoice_ref: d.description || null, is_deferrable: false, incremental: false, customer_id: null, payee_id: null,
        evidence: { document_id: null, content_hash: null, candidate_id: null, confirmed_field_id: null, source_role: 'baseline', page: null, quote: null, manual_attestation: 'Entered by the signed-in user in the app', override_reason: null },
      };
      if (isMock) {
        const recorded = { id: d.key, version: 1, financial_revision: 1, event, voided_at: null };
        mockRecordedEvents.set(d.key, recorded);
        return wait(recorded);
      }
      const previous = command.current;
      const revision = previous?.key === d.key ? previous.revision : (await orderfitApi.business(b)).financial_revision;
      command.current = { key: d.key, revision };
      return orderfitApi.createCashEvent(b, { expected_financial_revision: revision, event }, { idempotencyKey: d.key });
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

export const hasDisclosedPrice = (amount: string | undefined) => !!amount && /^\d+(?:\.\d{1,2})?$/.test(amount) && /[1-9]/.test(amount);

export function useRequestLinkOtp() {
  return useMutation({
    mutationFn: (v: { msisdn: string; consent: string; key: string }) =>
      isMock ? wait({ attempt_id: 'att-1', expires_at: '' }) : applinkApi.requestSubscriptionOtp(v.msisdn, v.consent, { idempotencyKey: v.key }),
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
export function useCharge(id: string | undefined, poll: boolean) {
  return useQuery({ queryKey: ['charge', id], enabled: !!id && poll && !isMock, queryFn: () => applinkApi.charge(id!), refetchInterval: (q) => !q.state.data || ['PENDING_OTP', 'SUBMITTED', 'UNKNOWN'].includes(q.state.data.state) ? 3000 : false });
}

export const useStartCharge = () =>
  useMutation({
    mutationFn: async (key: string) => {
      if (isMock) {
        mockChargeState = 'PENDING_OTP';
        return wait(mock.mockCharge('PENDING_OTP'));
      }
      return applinkApi.startCharge('plan', { idempotencyKey: key });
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
