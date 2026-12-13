import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, Text, View } from 'react-native';

import { fonts } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import { useConfirmOrderInputs, useEvaluateOrder, useUpdateOrder } from '@/lib/api/hooks';
import { clearOrderCommand, prepareOrderCommand } from '@/lib/api/order-command-store';
import { orderfitApi, type MobileOperationView, type MobileOrderReviewView, type MobileOrderView, type MobileUpdateOrder } from '@/lib/api/orderfit';
import { decisionError, findingText, useTx } from '@/lib/decision-text';
import { Body, DIcon, DScreen, GhostButton, Meta, PageTitle, PrimaryButton, SecondaryButton, useD } from './kit';

/** Payment terms exactly as the order contract takes them: an exact amount or basis points, never both. */
export type ProposedTerms = { advance_amount_minor?: string; advance_bps?: number; advance_date?: string; remaining_date?: string };

/**
 * A plan the engine checked against one saved state of the order. It is saved only while the order is still
 * exactly that state (same assessment, version, inputs and financial revision), or when an earlier attempt of
 * this same save already landed.
 */
export type PlanToSave = {
  checked: { evaluationId: string; version: number; inputVersion: number; financialRevision: number };
  terms: ProposedTerms;
};

type Finding = MobileOrderReviewView['findings'][number];
type Stage = 'save' | 'inputs' | 'confirm' | 'assess';
export type SaveState =
  | { kind: 'idle' }
  | { kind: 'working'; stage: Stage }
  | { kind: 'warnings'; hash: string; findings: Finding[] }
  | { kind: 'blocked'; findings: Finding[] }
  | { kind: 'failed'; error: unknown; retry: boolean; saved: boolean };

const CREATE_KEYS = ['public_ref', 'customer_id', 'order_date', 'delivery_date', 'payment_days', 'order_value_minor',
  'supplier_cost', 'payment_terms', 'costs', 'costing'] as const;
const POLL_MS = 1000;
const POLL_LIMIT = 120;

const same = (a?: string | number | null, b?: string | number | null) => (a ?? null) === (b ?? null);
/** True when the order already carries exactly these terms (an earlier attempt of this save landed). */
export function hasTerms(order: MobileOrderView, terms: ProposedTerms) {
  const saved = order.payment_terms;
  return !!saved && same(saved.advance_amount_minor, terms.advance_amount_minor) && same(saved.advance_bps, terms.advance_bps) &&
    same(saved.advance_date, terms.advance_date) && same(saved.remaining_date, terms.remaining_date);
}

/** The order's own fields, unchanged, with only the payment terms replaced. Nothing is recalculated here. */
function updateBody(order: MobileOrderView, terms: ProposedTerms, version: number): MobileUpdateOrder {
  const body: Record<string, unknown> = {};
  for (const key of CREATE_KEYS) {
    const value = order[key];
    if (value !== undefined && value !== null) body[key] = value;
  }
  body.payment_terms = terms;
  body.expected_version = version;
  return body as MobileUpdateOrder;
}

const terminal = (error: unknown) => error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 408 && error.status !== 429;
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Save → input review → confirm inputs → evaluate, with the existing endpoints and durable idempotent commands.
 * Every step re-reads the order first, so a retry after a dropped connection resumes where the server is, and
 * a change by someone else (version, inputs or financial revision) stops the flow instead of being overwritten.
 * It never accepts the order: that stays an explicit tap on Review.
 */
export function useSavePlan({ business, orderId, userScope, onAssessed }: {
  business: string; orderId: string; userScope: string; onAssessed: (evaluationId: string) => void;
}) {
  const qc = useQueryClient();
  const update = useUpdateOrder(orderId);
  const confirm = useConfirmOrderInputs(orderId);
  const evaluate = useEvaluateOrder(orderId);
  const [state, setState] = useState<SaveState>({ kind: 'idle' });
  const running = useRef(false);
  const alive = useRef(true);
  const last = useRef<PlanToSave | null>(null);
  useEffect(() => () => { alive.current = false; }, []);

  const set = (next: SaveState) => { if (alive.current) setState(next); };
  const review = async () => {
    const r = await orderfitApi.orderReview(business, orderId);
    qc.setQueryData(['order-review', business, orderId], r);
    return r;
  };
  /** Sends one durable command: the same body and version reuse the same idempotency key on retry. */
  const send = async <B,>(operation: 'update_order' | 'confirm_order' | 'evaluate_order', version: number, body: B, call: (key: string, body: B) => Promise<unknown>) => {
    const cmd = await prepareOrderCommand({ userScope, businessId: business, orderId, operation, expectedVersion: version, body });
    try {
      const result = await call(cmd.key, cmd.body);
      await clearOrderCommand(userScope, business, orderId, operation, cmd.key);
      return result;
    } catch (error) {
      if (terminal(error)) await clearOrderCommand(userScope, business, orderId, operation, cmd.key);
      throw error;
    }
  };

  async function run(plan: PlanToSave, acknowledged?: { hash: string; codes: string[] }) {
    if (running.current) return;
    running.current = true;
    last.current = plan;
    let saved = false;
    try {
      set({ kind: 'working', stage: 'save' });
      let r = await review();
      const c = plan.checked;
      if (r.order.status === 'accepted') throw new ApiError('Order already accepted', 'ORDER_ALREADY_ACCEPTED', 409);
      if (r.financial_revision !== c.financialRevision) throw new ApiError('Financial revision changed', 'STALE_EVALUATION', 409);
      saved = hasTerms(r.order, plan.terms);
      if (!saved) {
        if (r.version !== c.version || r.input_version !== c.inputVersion || r.order.live_evaluation_id !== c.evaluationId) {
          throw new ApiError('The order changed after this plan was checked', 'STALE_EVALUATION', 409);
        }
        await send('update_order', r.version, updateBody(r.order, plan.terms, r.version), (key, body) => update.mutateAsync({ key, body }));
        r = await review();
        if (!hasTerms(r.order, plan.terms)) throw new ApiError('The order changed while saving', 'STALE_EVALUATION', 409);
        saved = true;
      }

      if (!(r.order.status === 'confirmed' && r.confirmed_snapshot && !r.is_stale)) {
        set({ kind: 'working', stage: 'inputs' });
        const blocking = r.findings.filter((f) => f.blocking);
        if (blocking.length) { set({ kind: 'blocked', findings: blocking }); return; }
        const warnings = r.findings.filter((f) => !f.blocking);
        const codes = warnings.map((f) => f.code);
        if (!r.snapshot_hash) throw new ApiError('No snapshot to confirm', 'ORDER_NOT_CONFIRMED', 409);
        // Warnings are acknowledged only for this exact set of inputs; anything else asks again.
        if (warnings.length && (acknowledged?.hash !== r.snapshot_hash || codes.some((code) => !acknowledged.codes.includes(code)))) {
          set({ kind: 'warnings', hash: r.snapshot_hash, findings: warnings });
          return;
        }
        set({ kind: 'working', stage: 'confirm' });
        await send('confirm_order', r.version, {
          expected_version: r.version, expected_input_version: r.input_version, expected_financial_revision: r.financial_revision,
          snapshot_hash: r.snapshot_hash, acknowledged_warning_codes: codes,
        }, (key, body) => confirm.mutateAsync({ key, body }));
        r = await review();
      }

      set({ kind: 'working', stage: 'assess' });
      const snapshot = r.confirmed_snapshot;
      if (!snapshot || r.is_stale || r.order.status !== 'confirmed') throw new ApiError('Inputs are not confirmed', 'ORDER_NOT_CONFIRMED', 409);
      const fresh = async (id?: string | null) => {
        if (!id) return null;
        const ev = await orderfitApi.mobileEvaluation(business, id);
        return ev.snapshot_id === snapshot.snapshot_id && ev.input_version === r.input_version && ev.financial_revision === r.financial_revision && !ev.is_stale ? ev : null;
      };
      let evaluation = await fresh(r.order.live_evaluation_id);
      if (!evaluation) {
        // Resume an assessment already running for these inputs before asking for a new one.
        const ops = await orderfitApi.orderOperations(business, orderId);
        let op: MobileOperationView = ops.find((o) => o.snapshot_id === snapshot.snapshot_id && (o.status === 'pending' || o.status === 'running'))
          ?? await send('evaluate_order', r.version, {
            snapshot_id: snapshot.snapshot_id, expected_version: r.version,
            expected_input_version: r.input_version, expected_financial_revision: r.financial_revision,
          }, (key, body) => evaluate.mutateAsync({ key, body })) as MobileOperationView;
        for (let i = 0; (op.status === 'pending' || op.status === 'running') && i < POLL_LIMIT && alive.current; i++) {
          await sleep(POLL_MS);
          op = await orderfitApi.mobileOperation(business, op.operation_id);
        }
        if (!alive.current) return;
        if (op.status === 'failed') throw new ApiError(op.error_message ?? 'Evaluation failed', op.error_code ?? 'EVALUATION_FAILED', 500);
        if (op.status !== 'succeeded') throw new ApiError('Evaluation still running', 'EVALUATION_RUNNING', 503);
        r = await review();
        evaluation = await fresh(op.evaluation_id);
        if (!evaluation || r.order.live_evaluation_id !== evaluation.id) throw new ApiError('The assessment is out of date', 'STALE_EVALUATION', 409);
      }
      await qc.invalidateQueries({ queryKey: ['mobile-evaluation', business] });
      set({ kind: 'idle' });
      if (alive.current) onAssessed(evaluation.id);
    } catch (error) {
      set({ kind: 'failed', error, saved, retry: !terminal(error) || (error instanceof ApiError && error.status === 503) });
    } finally {
      running.current = false;
    }
  }

  return {
    state,
    busy: state.kind === 'working',
    start: (plan: PlanToSave) => void run(plan),
    acknowledge: (hash: string, codes: string[]) => { if (last.current) void run(last.current, { hash, codes }); },
    retry: () => { if (last.current) void run(last.current); },
    reset: () => set({ kind: 'idle' }),
  };
}

const STAGES: readonly { stage: Stage; label: 'Saving your payment terms' | 'Checking the order inputs' | 'Confirming the inputs' | 'Running a fresh assessment' }[] = [
  { stage: 'save', label: 'Saving your payment terms' },
  { stage: 'inputs', label: 'Checking the order inputs' },
  { stage: 'confirm', label: 'Confirming the inputs' },
  { stage: 'assess', label: 'Running a fresh assessment' },
];

/** The processing, warning, blocked and failure states of the save flow, in the redesigned layout. */
export function SavePlanScreen({ state, customer, onAcknowledge, onRetry, onBack, onWorkflow }: {
  state: Exclude<SaveState, { kind: 'idle' }>; customer: string;
  onAcknowledge: (hash: string, codes: string[]) => void; onRetry: () => void; onBack: () => void; onWorkflow: () => void;
}) {
  const D = useD();
  const tx = useTx();
  const [ackFor, setAckFor] = useState<string | null>(null);
  const at = state.kind === 'working' ? STAGES.findIndex((s) => s.stage === state.stage) : -1;
  const keptNote = tx('Your new payment terms are saved, but this order has no fresh assessment yet.');

  const footer = state.kind === 'working' ? undefined
    : state.kind === 'warnings' ? <>
      <PrimaryButton label={tx('Continue')} disabled={ackFor !== state.hash} onPress={() => onAcknowledge(state.hash, state.findings.map((f) => f.code))} />
      <GhostButton label={tx('Back to plan')} onPress={onBack} />
    </> : state.kind === 'blocked' ? <>
      <PrimaryButton label={tx('Open order workflow')} onPress={onWorkflow} />
      <GhostButton label={tx('Back to plan')} onPress={onBack} />
    </> : <>
      {state.retry ? <PrimaryButton label={tx('Try again')} onPress={onRetry} /> : null}
      {state.retry ? <GhostButton label={tx('Back to plan')} onPress={onBack} /> : <SecondaryButton label={tx('Back to plan')} onPress={onBack} />}
    </>;

  return (
    <DScreen title={tx('Review payment plan')} subtitle={customer} back={state.kind !== 'working'} footer={footer}>
      {state.kind === 'working' ? (
        <View accessibilityLiveRegion="polite" style={{ marginTop: 12 }}>
          <PageTitle header>{tx('Checking your new plan…')}</PageTitle>
          <Body style={{ marginTop: 6, color: D.text2 }}>{tx('This takes a few seconds. Your order is not confirmed until you tap Confirm on the next screen.')}</Body>
          <View style={{ marginTop: 20, gap: 14 }}>
            {STAGES.map((s, i) => (
              <View key={s.stage} style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                <View style={{ width: 24, height: 24, borderRadius: 12, alignItems: 'center', justifyContent: 'center', backgroundColor: i < at ? D.safe.bg : D.surface2 }}>
                  {i < at ? <DIcon name="check" size={14} color={D.safe.ink} /> : i === at ? <ActivityIndicator size="small" color={D.brandStrong} /> : null}
                </View>
                <Text style={{ flex: 1, color: i <= at ? D.text : D.text3, fontFamily: i === at ? fonts.textSemi : fonts.text, fontSize: 16, lineHeight: 22 }}>{tx(s.label)}</Text>
              </View>
            ))}
          </View>
        </View>
      ) : state.kind === 'warnings' ? (
        <View style={{ marginTop: 12 }}>
          <PageTitle header>{tx('Check these warnings')}</PageTitle>
          <Body style={{ marginTop: 6, color: D.text2 }}>{tx('Your payment terms are saved. OrderFit found these warnings in the order inputs. Read them before the inputs are confirmed.')}</Body>
          <View style={{ marginTop: 16, gap: 10 }}>
            {state.findings.map((f, i) => (
              <View key={f.code + i} style={{ flexDirection: 'row', gap: 10, padding: 14, borderRadius: 14, backgroundColor: D.adjust.bg }}>
                <DIcon name="info" size={18} color={D.adjust.ink} />
                <Text style={{ flex: 1, color: D.text, fontFamily: fonts.text, fontSize: 15, lineHeight: 22 }}>{findingText(f, tx)}</Text>
              </View>
            ))}
          </View>
          <Pressable accessibilityRole="checkbox" aria-checked={ackFor === state.hash} accessibilityState={{ checked: ackFor === state.hash }}
            onPress={() => setAckFor(ackFor === state.hash ? null : state.hash)}
            style={{ marginTop: 16, minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 12 }}>
            <View style={{ width: 24, height: 24, borderRadius: 6, borderWidth: 2, borderColor: ackFor === state.hash ? D.brandStrong : D.borderStrong,
              backgroundColor: ackFor === state.hash ? D.brandStrong : 'transparent', alignItems: 'center', justifyContent: 'center' }}>
              {ackFor === state.hash ? <DIcon name="check" size={14} color={D.onBrand} /> : null}
            </View>
            <Text style={{ flex: 1, color: D.text, fontFamily: fonts.textSemi, fontSize: 16, lineHeight: 22 }}>{tx('I have read these warnings')}</Text>
          </Pressable>
        </View>
      ) : state.kind === 'blocked' ? (
        <View style={{ marginTop: 12, gap: 12 }}>
          <PageTitle header>{tx("This plan can't be checked yet")}</PageTitle>
          <Body style={{ color: D.text2 }}>{tx('Your payment terms are saved, but the order inputs need fixing before OrderFit can assess them.')}</Body>
          {state.findings.map((f, i) => (
            <View key={f.code + i} accessibilityRole="alert" style={{ flexDirection: 'row', gap: 10, padding: 14, borderRadius: 14, backgroundColor: D.risk.bg }}>
              <DIcon name="lock" size={18} color={D.risk.ink} />
              <Text style={{ flex: 1, color: D.text, fontFamily: fonts.text, fontSize: 15, lineHeight: 22 }}>{findingText(f, tx)}</Text>
            </View>
          ))}
        </View>
      ) : (
        <View style={{ marginTop: 12, gap: 12 }}>
          <PageTitle header>{tx("We couldn't finish checking this plan")}</PageTitle>
          <View accessibilityRole="alert" style={{ padding: 14, borderRadius: 14, borderWidth: 1, borderColor: D.risk.border, backgroundColor: D.risk.bg }}>
            <Text style={{ color: D.risk.ink, fontFamily: fonts.textSemi, fontSize: 15, lineHeight: 22 }}>{decisionError(state.error, tx)}</Text>
          </View>
          {state.saved ? <Meta>{keptNote}</Meta> : null}
        </View>
      )}
    </DScreen>
  );
}
