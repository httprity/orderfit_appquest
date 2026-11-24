/**
 * MOCK SERVER engine for Order fitting (EXPO_PUBLIC_DATA_MODE=mock).
 *
 * Like data.ts, this file stands in for the backend. Screens never import it; hooks.ts calls
 * it and shows its results like server responses.
 *
 * The user fixes the advance percentage. Everything else starts from the existing schedule
 * (advance on Day 1, balance on the order's payment day). If cash falls below the reserve,
 * the engine searches the business data for corrective actions and validates every plan with
 * the same day-by-day cash rules as the existing synthetic series (data.ts):
 * - Day N is the evaluation start date + N days.
 * - Each day, outflows are applied before inflows (conservative same-day rule).
 * - A day breaches when its trough is below the reserve; equal to the reserve is safe.
 * - Moved payments are moved, never duplicated: a collected invoice leaves its old date,
 *   a deferred bill stays in the projection on its new date.
 * The advance percentage is never changed by any action.
 *
 * Money is integer minor units. Only type imports from '@/…' so node can run the check script.
 */
import type { Breach, CashEventView, DealView, EvaluationResultV1, Series, SeriesPoint } from '@/lib/api/generated-api';

const ORDER_RECEIPT_KINDS = ['order_deposit', 'order_receipt', 'order_final_receipt', 'order_stage_receipt'];
const DAY_MS = 86_400_000;
/** Existing schedule convention for an advance (the recommended options use Day 1). */
export const BASELINE_ADVANCE_DAY = 1;
const MAX_COMBINATION_CANDIDATES = 8;

/* ---------- inputs ---------- */

export type EngineFlow = {
  readonly key: string;
  readonly date: string;
  readonly direction: 'in' | 'out';
  readonly amountMinor: string;
  /** Cash event / cost kind, or customer_advance | customer_milestone | customer_remaining. */
  readonly kind: string;
  readonly label: string | null;
  readonly counterparty: string | null;
  readonly invoiceRef: string | null;
  /** Order-specific cost (excluded from the "without order" check). */
  readonly orderCost: boolean;
  /** An outstanding customer invoice that is expected, not yet received. */
  readonly receivable: boolean;
  /** Set on flows an action moved: what changed, for the event list. */
  readonly proposed?: FitAction['kind'];
};

export type FittingData = {
  /** Supplier obligations explicitly eligible for later payment. */
  readonly supplierTerms: readonly { readonly flowKey: string; readonly maxDelayDays: number; readonly partial: boolean }[];
  /** Order costs the production plan allows to be bought later, before delivery. */
  readonly production: readonly { readonly flowKey: string; readonly maxStageMinor: string; readonly latestDate: string; readonly deliveryDate: string; readonly reason: string }[];
  /** Customer milestones tied to completed work (date the work is done). */
  readonly workMilestones: readonly { readonly key: string; readonly date: string; readonly label: string; readonly maxBps: number }[];
};

export type EngineInput = {
  readonly dealId: string;
  readonly currency: Series['currency'];
  readonly evaluationId: string;
  readonly basis: { readonly dealVersion: number; readonly inputVersion: number; readonly financialRevision: number };
  readonly startDate: string;
  readonly coverageThrough: string;
  readonly openingMinor: string;
  readonly reserveMinor: string;
  readonly orderValueMinor: string;
  /** Existing balance payment day of the order (relative to the start date). */
  readonly paymentDay: number;
  /** Every known flow except this order's own customer receipts (those follow the schedule). */
  readonly flows: readonly EngineFlow[];
  readonly fitting: FittingData;
  /** The existing "without order" comparison line, by date. */
  readonly comparison: readonly { readonly date: string; readonly trough: string; readonly close: string }[];
};

/* ---------- actions and results ---------- */

export type Approval = 'customer' | 'supplier' | 'operations';

export type FitAction =
  | { readonly kind: 'collect_receivable'; readonly id: string; readonly flowKey: string; readonly amountMinor: string; readonly fromDate: string; readonly toDate: string }
  | { readonly kind: 'defer_supplier'; readonly id: string; readonly flowKey: string; readonly amountMinor: string; readonly totalMinor: string; readonly fromDate: string; readonly toDate: string }
  | { readonly kind: 'stage_production'; readonly id: string; readonly flowKey: string; readonly amountMinor: string; readonly totalMinor: string; readonly fromDate: string; readonly toDate: string; readonly deliveryDate: string }
  | { readonly kind: 'advance_earlier'; readonly id: string; readonly amountMinor: string; readonly fromDate: string; readonly toDate: string }
  | { readonly kind: 'work_milestone'; readonly id: string; readonly milestoneKey: string; readonly bps: number; readonly amountMinor: string; readonly fromDate: string; readonly toDate: string };

export const approvalOf = (a: FitAction): Approval => a.kind === 'defer_supplier' ? 'supplier' : a.kind === 'stage_production' ? 'operations' : 'customer';
/** Actions whose cash depends on someone else paying earlier. */
const uncertain = (a: FitAction) => approvalOf(a) === 'customer';

export type PaymentLine = { readonly key: 'advance' | 'milestone' | 'remaining'; readonly bps: number; readonly amountMinor: string; readonly date: string };
export type FitState = 'safe_current' | 'conditional' | 'unresolved';

export type FitResult = {
  readonly dealId: string;
  readonly evaluationId: string;
  readonly basis: EngineInput['basis'];
  readonly currency: Series['currency'];
  readonly startDate: string;
  readonly advanceBps: number;
  readonly payments: readonly PaymentLine[];
  readonly actions: readonly FitAction[];
  readonly state: FitState;
  readonly hard_feasible: boolean;
  readonly reserve_minor: string;
  readonly lowest_balance_minor: string;
  readonly lowest_date: string;
  readonly lowest_headroom_minor: string;
  /** max(0, reserve − lowest): a diagnostic, not a promise that this amount on any date fixes it. */
  readonly funding_gap_minor: string;
  readonly first_breach_date: string | null;
  readonly first_negative_date: string | null;
  /** First day back at or above the reserve after the last shortage (null if never within the horizon). */
  readonly recovered_date: string | null;
  /** Span from the first to the last day below the reserve. */
  readonly shortage_days: number;
  /** Days actually below the reserve (recovered days in between are not counted). */
  readonly days_below_reserve: number;
  readonly breaches: readonly Breach[];
  /** Largest outflows up to the lowest day. */
  readonly causes: readonly { readonly key: string; readonly label: string | null; readonly kind: string; readonly date: string; readonly amountMinor: string }[];
  /** Working capital that would still be needed, validated by simulation; null when safe. */
  readonly funding_needed: null | { readonly amountMinor: string; readonly byDate: string } | { readonly amountMinor: null; readonly byDate: null };
  readonly opening_below_reserve: boolean;
  readonly baseline_first_breach_date: string | null;
  readonly horizon_end: string;
  readonly coverage_through: string;
  readonly beyond_coverage: boolean;
  readonly series: Series;
  readonly flows: readonly EngineFlow[];
};

export type MissingInfo = 'NO_RECEIVABLES' | 'NO_SUPPLIER_TERMS' | 'NO_PRODUCTION_PLAN' | 'NO_WORK_MILESTONES';

export type FitSearch = {
  readonly advanceBps: number;
  readonly state: FitState;
  /** The fixed advance on the existing schedule, with no actions. */
  readonly before: FitResult;
  /** Recommended plan (safe), or the best partial plan when nothing is safe. */
  readonly plan: FitResult;
  /** Every action found that improves the situation on its own, for the user to toggle. */
  readonly candidates: readonly FitAction[];
  readonly missing: readonly MissingInfo[];
};

export type FitError = 'INVALID_PERCENT' | 'INVALID_ACTION' | 'CONFLICTING_ACTIONS';

/* ---------- dates, percent, money ---------- */

function isoToMs(iso: string): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return null;
  const ms = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return new Date(ms).toISOString().slice(0, 10) === iso ? ms : null;
}

export function dateOfDay(startDate: string, day: number): string {
  const ms = isoToMs(startDate);
  if (ms === null) throw new Error('Invalid start date');
  return new Date(ms + day * DAY_MS).toISOString().slice(0, 10);
}

export function dayOfDate(startDate: string, iso: string): number | null {
  const a = isoToMs(startDate);
  const b = isoToMs(iso);
  return a === null || b === null ? null : Math.round((b - a) / DAY_MS);
}

/** "10", "23.5", "45.25" → basis points. Up to two decimals, 0–100. */
export function parsePercent(text: string): { ok: true; bps: number } | { ok: false; error: 'empty' | 'invalid' | 'range' } {
  const value = text.trim();
  if (!value) return { ok: false, error: 'empty' };
  const m = /^(\d{1,3})(?:\.(\d{1,2}))?$/.exec(value);
  if (!m) return { ok: false, error: 'invalid' };
  const bps = Number(m[1]) * 100 + Number((m[2] ?? '').padEnd(2, '0'));
  return bps > 10000 ? { ok: false, error: 'range' } : { ok: true, bps };
}

export const formatBps = (bps: number) => `${Math.floor(bps / 100)}${bps % 100 ? `.${String(bps % 100).padStart(2, '0').replace(/0$/, '')}` : ''}%`;

const share = (orderMinor: string, bps: number) => (BigInt(orderMinor) * BigInt(bps) * 2n + 10000n) / 20000n;

/** Advance / milestone / remaining split; rounded half up, the balance takes the difference. */
export function quoteTerms(orderMinor: string, advanceBps: number, milestoneBps = 0) {
  const advance = share(orderMinor, advanceBps);
  const milestone = share(orderMinor, milestoneBps);
  return { advanceMinor: String(advance), milestoneMinor: String(milestone), remainingMinor: String(BigInt(orderMinor) - advance - milestone), remainingBps: 10000 - advanceBps - milestoneBps };
}

/** a − b in minor units (e.g. fitted lowest cash − original lowest cash). */
export const differenceMinor = (a: string, b: string) => String(BigInt(a) - BigInt(b));

const safeInt = (minor: string, what: string) => {
  const n = Number(minor);
  if (!/^-?\d+$/.test(minor) || !Number.isSafeInteger(n)) throw new Error(`${what} is not an exact amount`);
  return n;
};

/* ---------- building the input ---------- */

export type FittingSource = {
  readonly openInvoices: readonly { readonly id: string; readonly customer_id: string; readonly invoice_ref: string; readonly amount_minor: string; readonly expected_date: string }[];
  readonly supplierTerms: readonly { readonly flow_key: string; readonly max_delay_days: number; readonly partial: boolean; readonly payee_id?: string }[];
  readonly production: readonly { readonly flow_key: string; readonly max_stage_minor: string; readonly latest_date: string; readonly delivery_date: string; readonly reason: string }[];
  readonly workMilestones: readonly { readonly key: string; readonly date: string; readonly label: string; readonly max_bps: number }[];
};

export function engineInputFor(args: {
  deal: DealView;
  evaluation: EvaluationResultV1;
  businessEvents: readonly CashEventView[];
  comparison: readonly SeriesPoint[];
  source: FittingSource | null;
  names: { readonly customers: Readonly<Record<string, string>>; readonly payees: Readonly<Record<string, string>> };
}): { ok: true; input: EngineInput } | { ok: false; missing: readonly string[] } {
  const { deal, evaluation, source, names } = args;
  const opening = deal.opening_cash_minor ?? deal.inputs.opening_cash_minor;
  const reserve = deal.inputs.reserve_minor;
  const value = deal.order_value_minor ?? deal.inputs.order_value_minor;
  const start = evaluation.start_date || deal.start_date;
  const missing = [
    opening == null ? 'opening_cash' : null,
    reserve == null ? 'reserve' : null,
    value == null || !/[1-9]/.test(value) ? 'order_value' : null,
    isoToMs(start ?? '') === null ? 'start_date' : null,
    deal.inputs.payment_days == null ? 'payment_days' : null,
  ].filter((m): m is string => m !== null);
  if (missing.length) return { ok: false, missing };

  const events = args.businessEvents.filter((e) => !e.voided_at && !(e.event.deal_id === deal.id && ORDER_RECEIPT_KINDS.includes(e.event.kind)));
  const eventIds = new Set(events.map((e) => e.id));
  const flows: EngineFlow[] = [
    ...events.map((e) => ({
      key: e.id, date: e.event.event_date, direction: e.event.direction, amountMinor: e.event.amount_minor, kind: e.event.kind,
      label: e.event.description ?? e.event.invoice_ref,
      counterparty: (e.event.customer_id && names.customers[e.event.customer_id]) || names.payees[e.event.payee_id ?? source?.supplierTerms.find((s) => s.flow_key === e.id)?.payee_id ?? ''] || null,
      invoiceRef: e.event.invoice_ref,
      orderCost: e.event.deal_id === deal.id && e.event.direction === 'out' && e.event.incremental,
      receivable: e.event.direction === 'in' && e.event.certainty === 'expected' && e.event.kind === 'ar_collection',
    })),
    ...deal.inputs.costs.filter((c) => !c.event_id || !eventIds.has(c.event_id)).map((c) => ({
      key: c.cost_key, date: c.event_date, direction: 'out' as const, amountMinor: c.amount_minor, kind: c.kind, label: c.invoice_ref,
      counterparty: (c.payee_id && names.payees[c.payee_id]) || null, invoiceRef: c.invoice_ref, orderCost: true, receivable: false,
    })),
    ...(source?.openInvoices ?? []).filter((i) => !eventIds.has(i.id)).map((i) => ({
      key: i.id, date: i.expected_date, direction: 'in' as const, amountMinor: i.amount_minor, kind: 'ar_collection', label: i.invoice_ref,
      counterparty: names.customers[i.customer_id] ?? null, invoiceRef: i.invoice_ref, orderCost: false, receivable: true,
    })),
  ];
  return {
    ok: true,
    input: {
      dealId: deal.id,
      currency: deal.currency,
      evaluationId: evaluation.id,
      basis: { dealVersion: deal.version, inputVersion: deal.input_version, financialRevision: deal.financial_revision },
      startDate: start,
      coverageThrough: evaluation.coverage_through >= start ? evaluation.coverage_through : dateOfDay(start, 30),
      openingMinor: opening!,
      reserveMinor: reserve!,
      orderValueMinor: value!,
      paymentDay: deal.inputs.payment_days!,
      flows,
      fitting: {
        supplierTerms: (source?.supplierTerms ?? []).map((s) => ({ flowKey: s.flow_key, maxDelayDays: s.max_delay_days, partial: s.partial })),
        production: (source?.production ?? []).map((p) => ({ flowKey: p.flow_key, maxStageMinor: p.max_stage_minor, latestDate: p.latest_date, deliveryDate: p.delivery_date, reason: p.reason })),
        workMilestones: (source?.workMilestones ?? []).map((m) => ({ key: m.key, date: m.date, label: m.label, maxBps: m.max_bps })),
      },
      comparison: args.comparison.map((p) => ({ date: p.date, trough: p.baseline_trough_minor, close: p.baseline_close_minor })),
    },
  };
}

/* ---------- simulation ---------- */

type Prepared = {
  input: EngineInput;
  opening: number;
  reserve: number;
  order: string;
  coverageDay: number;
  flows: { flow: EngineFlow; day: number; amount: number }[];
};
type Item = { flow: EngineFlow; day: number; amount: number };
type Run = { lowest: number; lowestDay: number; firstBreach: number; lastBreach: number; end: number; troughs: number[]; closes: number[] };

function prepare(input: EngineInput): Prepared {
  safeInt(input.orderValueMinor, 'Order value');
  return {
    input,
    opening: safeInt(input.openingMinor, 'Opening cash'),
    reserve: safeInt(input.reserveMinor, 'Reserve'),
    order: input.orderValueMinor,
    coverageDay: Math.max(0, dayOfDate(input.startDate, input.coverageThrough) ?? 0),
    flows: input.flows.flatMap((flow) => {
      const day = dayOfDate(input.startDate, flow.date);
      return day === null || day < 0 ? [] : [{ flow, day, amount: safeInt(flow.amountMinor, 'Cash event') }];
    }),
  };
}

const pay = (key: PaymentLine['key'], amount: string, day: number, p: Prepared): Item => ({
  flow: { key: `custom-${key}`, date: dateOfDay(p.input.startDate, day), direction: 'in', amountMinor: amount, kind: `customer_${key}`, label: null, counterparty: null, invoiceRef: null, orderCost: false, receivable: false },
  day, amount: Number(amount),
});

/** Applies the schedule and actions; returns the flows to simulate and the payment lines. */
function scenario(p: Prepared, advanceBps: number, actions: readonly FitAction[]): { items: Item[]; payments: PaymentLine[] } {
  const { input } = p;
  const day = (iso: string) => dayOfDate(input.startDate, iso)!;
  const milestone = actions.find((a) => a.kind === 'work_milestone');
  const earlier = actions.find((a) => a.kind === 'advance_earlier');
  const q = quoteTerms(p.order, advanceBps, milestone?.kind === 'work_milestone' ? milestone.bps : 0);
  const payments: PaymentLine[] = [];
  const items: Item[] = [];
  const addPayment = (key: PaymentLine['key'], bps: number, amount: string, d: number) => {
    if (bps <= 0) return;
    payments.push({ key, bps, amountMinor: amount, date: dateOfDay(input.startDate, d) });
    items.push(pay(key, amount, d, p));
  };
  addPayment('advance', advanceBps, q.advanceMinor, earlier ? day(earlier.toDate) : BASELINE_ADVANCE_DAY);
  if (milestone?.kind === 'work_milestone') addPayment('milestone', milestone.bps, q.milestoneMinor, day(milestone.toDate));
  addPayment('remaining', q.remainingBps, q.remainingMinor, input.paymentDay);

  for (const it of p.flows) {
    const action = actions.find((a) => 'flowKey' in a && a.flowKey === it.flow.key);
    if (!action) { items.push(it); continue; }
    const moved = action.kind === 'collect_receivable' ? it.amount : Number(action.amountMinor);
    const toDay = day(action.toDate);
    if (it.amount - moved > 0) items.push({ ...it, amount: it.amount - moved, flow: { ...it.flow, amountMinor: String(it.amount - moved) } });
    items.push({ flow: { ...it.flow, key: `${it.flow.key}-moved`, date: action.toDate, amountMinor: String(moved), proposed: action.kind }, day: toDay, amount: moved });
  }
  return { items, payments };
}

function walk(p: Prepared, items: readonly Item[], extra?: { day: number; amount: number }): Run {
  const end = Math.max(p.coverageDay, ...items.map((i) => i.day));
  const out = new Array<number>(end + 1).fill(0);
  const inn = new Array<number>(end + 1).fill(0);
  for (const i of items) (i.flow.direction === 'out' ? out : inn)[i.day] += i.amount;
  if (extra) inn[extra.day] += extra.amount;
  let close = p.opening;
  const r: Run = { lowest: Infinity, lowestDay: 0, firstBreach: -1, lastBreach: -1, end, troughs: [], closes: [] };
  for (let d = 0; d <= end; d++) {
    const trough = close - out[d];
    close = trough + inn[d];
    r.troughs.push(trough);
    r.closes.push(close);
    if (trough < r.lowest) { r.lowest = trough; r.lowestDay = d; }
    if (trough < p.reserve) { if (r.firstBreach < 0) r.firstBreach = d; r.lastBreach = d; }
  }
  return r;
}

const runOf = (p: Prepared, adv: number, actions: readonly FitAction[]) => walk(p, scenario(p, adv, actions).items);

/** Smallest single injection (on the day before the first breach) that keeps the reserve. */
function fundingFor(p: Prepared, items: readonly Item[], run: Run): FitResult['funding_needed'] {
  if (run.firstBreach < 0) return null;
  if (run.firstBreach === 0) return { amountMinor: null, byDate: null };
  const amount = Math.max(...run.troughs.slice(run.firstBreach).map((t) => p.reserve - t));
  const day = run.firstBreach - 1;
  if (walk(p, items, { day, amount }).firstBreach >= 0) throw new Error('Funding check failed');
  return { amountMinor: String(amount), byDate: dateOfDay(p.input.startDate, day) };
}

function result(p: Prepared, adv: number, actions: readonly FitAction[]): FitResult {
  const { input } = p;
  const date = (d: number) => dateOfDay(input.startDate, d);
  const { items, payments } = scenario(p, adv, actions);
  const run = walk(p, items);
  const reserve = p.reserve;

  const cmp = new Map(input.comparison.map((c) => [c.date, c]));
  let last = { trough: input.openingMinor, close: input.openingMinor };
  const points: SeriesPoint[] = run.troughs.map((trough, d) => {
    const iso = date(d);
    const c = cmp.get(iso);
    // Past the comparison line's last known day no further events are known: carry its close.
    last = c ? { trough: c.trough, close: c.close } : { trough: last.close, close: last.close };
    return { date: iso, baseline_trough_minor: last.trough, baseline_close_minor: last.close, candidate_trough_minor: String(trough), candidate_close_minor: String(run.closes[d]), reserve_minor: input.reserveMinor, effective_floor_minor: input.reserveMinor };
  });

  const breaches: Breach[] = [];
  run.troughs.forEach((t, i) => {
    if (t >= reserve || (i > 0 && run.troughs[i - 1] < reserve)) return;
    let j = i;
    while (j + 1 < run.troughs.length && run.troughs[j + 1] < reserve) j++;
    breaches.push({ start_date: date(i), end_date: date(j), worst_headroom_minor: String(Math.min(...run.troughs.slice(i, j + 1)) - reserve) });
  });

  // Without this order: no customer payments and no order-specific costs.
  const baseline = walk(p, p.flows.filter((i) => !i.flow.orderCost));
  const firstNegative = run.troughs.findIndex((t) => t < 0);
  const causes = items.filter((i) => i.flow.direction === 'out' && i.day <= run.lowestDay)
    .sort((a, b) => b.amount - a.amount).slice(0, 3).sort((a, b) => a.day - b.day)
    .map((i) => ({ key: i.flow.key, label: i.flow.label, kind: i.flow.kind, date: date(i.day), amountMinor: String(i.amount) }));
  const safe = run.firstBreach < 0;

  return {
    dealId: input.dealId,
    evaluationId: input.evaluationId,
    basis: input.basis,
    currency: input.currency,
    startDate: input.startDate,
    advanceBps: adv,
    payments,
    actions,
    state: safe ? (actions.length ? 'conditional' : 'safe_current') : 'unresolved',
    hard_feasible: safe,
    reserve_minor: input.reserveMinor,
    lowest_balance_minor: String(run.lowest),
    lowest_date: date(run.lowestDay),
    lowest_headroom_minor: String(run.lowest - reserve),
    funding_gap_minor: String(Math.max(0, reserve - run.lowest)),
    first_breach_date: safe ? null : date(run.firstBreach),
    first_negative_date: firstNegative >= 0 ? date(firstNegative) : null,
    recovered_date: safe || run.lastBreach >= run.end ? null : date(run.lastBreach + 1),
    shortage_days: safe ? 0 : run.lastBreach - run.firstBreach + 1,
    days_below_reserve: run.troughs.filter((t) => t < reserve).length,
    breaches,
    causes,
    funding_needed: fundingFor(p, items, run),
    opening_below_reserve: p.opening < reserve,
    baseline_first_breach_date: baseline.firstBreach >= 0 ? date(baseline.firstBreach) : null,
    horizon_end: date(run.end),
    coverage_through: input.coverageThrough,
    beyond_coverage: run.end > p.coverageDay,
    series: { evaluation_id: input.evaluationId, option_key: 'fitted', scenario: 'base', currency: input.currency, exponent: 2, points },
    flows: items.map((i) => i.flow).sort((a, b) => a.date.localeCompare(b.date) || (a.direction === b.direction ? 0 : a.direction === 'out' ? -1 : 1)),
  };
}

/* ---------- action eligibility (only what the data allows) ---------- */

function validAction(p: Prepared, adv: number, a: FitAction): boolean {
  const { input } = p;
  const day = (iso: string) => dayOfDate(input.startDate, iso);
  const flow = 'flowKey' in a ? p.flows.find((f) => f.flow.key === a.flowKey) : undefined;
  const to = day(a.toDate);
  if (to === null || to < 0) return false;
  switch (a.kind) {
    case 'collect_receivable':
      return !!flow && flow.flow.receivable && to < flow.day && a.amountMinor === flow.flow.amountMinor;
    case 'defer_supplier': {
      const terms = input.fitting.supplierTerms.find((s) => s.flowKey === a.flowKey);
      const amount = Number(a.amountMinor);
      return !!flow && !!terms && flow.flow.direction === 'out' && to > flow.day && to <= flow.day + terms.maxDelayDays && amount > 0 && amount <= flow.amount && (terms.partial || amount === flow.amount);
    }
    case 'stage_production': {
      const plan = input.fitting.production.find((s) => s.flowKey === a.flowKey);
      const amount = Number(a.amountMinor);
      const latest = plan ? day(plan.latestDate) : null;
      return !!flow && !!plan && latest !== null && flow.flow.direction === 'out' && to > flow.day && to <= latest && plan.latestDate <= plan.deliveryDate && amount > 0 && amount <= Math.min(flow.amount, Number(plan.maxStageMinor));
    }
    case 'advance_earlier':
      return adv > 0 && to < BASELINE_ADVANCE_DAY;
    case 'work_milestone': {
      const m = input.fitting.workMilestones.find((w) => w.key === a.milestoneKey);
      return !!m && m.date === a.toDate && a.bps > 0 && a.bps <= m.maxBps && adv + a.bps < 10000 && to < input.paymentDay;
    }
  }
}

const conflictKey = (a: FitAction) => ('flowKey' in a ? `flow:${a.flowKey}` : a.kind);

/** Re-simulates a user-selected set of actions with the fixed advance. */
export function evaluatePlan(input: EngineInput, advanceBps: number, actions: readonly FitAction[]): { ok: true; result: FitResult } | { ok: false; error: FitError } {
  if (!Number.isInteger(advanceBps) || advanceBps < 0 || advanceBps > 10000) return { ok: false, error: 'INVALID_PERCENT' };
  const p = prepare(input);
  if (new Set(actions.map(conflictKey)).size !== actions.length) return { ok: false, error: 'CONFLICTING_ACTIONS' };
  if (!actions.every((a) => validAction(p, advanceBps, a))) return { ok: false, error: 'INVALID_ACTION' };
  return { ok: true, result: result(p, advanceBps, actions) };
}

/* ---------- search ---------- */

type Candidate = { variants: FitAction[]; strong: FitAction };

const amountSteps = (max: number) => {
  const step = Math.max(100000, Math.ceil(max / 20 / 100000) * 100000);
  const steps: number[] = [];
  for (let a = step; a < max; a += step) steps.push(a);
  steps.push(max);
  return steps;
};

/** Every parameter choice the data allows, ordered from the smallest change to the largest. */
function variantsFor(p: Prepared, adv: number, breachDay: number): FitAction[][] {
  const { input } = p;
  const date = (d: number) => dateOfDay(input.startDate, d);
  const groups: FitAction[][] = [];
  for (const f of p.flows) {
    if (f.flow.receivable && f.day >= breachDay && breachDay > 0) {
      const v: FitAction[] = [];
      for (let d = f.day - 1; d >= 0; d--) v.push({ kind: 'collect_receivable', id: `collect:${f.flow.key}`, flowKey: f.flow.key, amountMinor: f.flow.amountMinor, fromDate: f.flow.date, toDate: date(d) });
      groups.push(v);
    }
    const terms = input.fitting.supplierTerms.find((s) => s.flowKey === f.flow.key);
    if (terms && f.flow.direction === 'out') {
      const v: FitAction[] = [];
      for (const amount of terms.partial ? amountSteps(f.amount) : [f.amount]) {
        for (let d = f.day + 1; d <= f.day + terms.maxDelayDays; d++) v.push({ kind: 'defer_supplier', id: `defer:${f.flow.key}`, flowKey: f.flow.key, amountMinor: String(amount), totalMinor: f.flow.amountMinor, fromDate: f.flow.date, toDate: date(d) });
      }
      groups.push(v);
    }
    const plan = input.fitting.production.find((s) => s.flowKey === f.flow.key);
    const latest = plan ? dayOfDate(input.startDate, plan.latestDate) : null;
    if (plan && latest !== null && f.flow.direction === 'out' && plan.latestDate <= plan.deliveryDate) {
      const v: FitAction[] = [];
      for (const amount of amountSteps(Math.min(f.amount, Number(plan.maxStageMinor)))) {
        for (let d = f.day + 1; d <= latest; d++) v.push({ kind: 'stage_production', id: `stage:${f.flow.key}`, flowKey: f.flow.key, amountMinor: String(amount), totalMinor: f.flow.amountMinor, fromDate: f.flow.date, toDate: date(d), deliveryDate: plan.deliveryDate });
      }
      groups.push(v);
    }
  }
  if (adv > 0 && BASELINE_ADVANCE_DAY > 0) {
    groups.push([{ kind: 'advance_earlier', id: 'advance_earlier', amountMinor: quoteTerms(p.order, adv).advanceMinor, fromDate: date(BASELINE_ADVANCE_DAY), toDate: date(0) }]);
  }
  for (const m of input.fitting.workMilestones) {
    const v: FitAction[] = [];
    for (let bps = 500; bps <= m.maxBps && adv + bps < 10000; bps += 500) v.push({ kind: 'work_milestone', id: `milestone:${m.key}`, milestoneKey: m.key, bps, amountMinor: quoteTerms(p.order, adv, bps).milestoneMinor, fromDate: date(input.paymentDay), toDate: m.date });
    if (v.length) groups.push(v);
  }
  return groups.map((g) => g.filter((a) => validAction(p, adv, a))).filter((g) => g.length > 0);
}

/** Lower is better: still-needed funding first, then a higher low point. */
const score = (p: Prepared, items: Item[], run: Run) => {
  const funding = fundingFor(p, items, run);
  return funding === null ? -Infinity : funding.amountMinor === null ? Infinity : Number(funding.amountMinor) - run.lowest / 1e9;
};
const scoreOf = (p: Prepared, adv: number, actions: readonly FitAction[]) => {
  const { items } = scenario(p, adv, actions);
  return score(p, items, walk(p, items));
};

export function fitOrder(input: EngineInput, advanceBps: number): FitSearch {
  const p = prepare(input);
  const before = result(p, advanceBps, []);
  const missing: MissingInfo[] = [
    !p.flows.some((f) => f.flow.receivable) ? 'NO_RECEIVABLES' as const : null,
    !input.fitting.supplierTerms.length ? 'NO_SUPPLIER_TERMS' as const : null,
    !input.fitting.production.length ? 'NO_PRODUCTION_PLAN' as const : null,
    !input.fitting.workMilestones.length ? 'NO_WORK_MILESTONES' as const : null,
  ].filter((m): m is MissingInfo => m !== null);
  if (before.hard_feasible) return { advanceBps, state: 'safe_current', before, plan: before, candidates: [], missing };

  const baseRun = runOf(p, advanceBps, []);
  const baseScore = scoreOf(p, advanceBps, []);
  // Strongest variant of each action on its own; keep only actions that help.
  const candidates: Candidate[] = variantsFor(p, advanceBps, baseRun.firstBreach).flatMap((variants) => {
    let strong = variants[0];
    let best = Infinity;
    for (const v of variants) {
      const s = scoreOf(p, advanceBps, [v]);
      if (s < best) { best = s; strong = v; }
    }
    return best < baseScore ? [{ variants, strong }] : [];
  }).sort((a, b) => scoreOf(p, advanceBps, [a.strong]) - scoreOf(p, advanceBps, [b.strong])).slice(0, MAX_COMBINATION_CANDIDATES);

  /** Smallest change for each action that keeps the whole plan safe, others fixed. */
  const tighten = (plan: Candidate[]): FitAction[] => {
    const chosen = plan.map((c) => c.strong);
    plan.forEach((c, i) => {
      const smallest = c.variants.find((v) => runOf(p, advanceBps, chosen.map((a, j) => (j === i ? v : a))).firstBreach < 0);
      if (smallest) chosen[i] = smallest;
    });
    return chosen;
  };

  // Fewest actions first; then fewer customer-dependent collections, then fewer approvals, then less money moved.
  let bestPlan: FitAction[] | null = null;
  const n = candidates.length;
  for (let size = 1; size <= n && !bestPlan; size++) {
    let bestKey: number[] | null = null;
    for (let mask = 1; mask < 1 << n; mask++) {
      if (popcount(mask) !== size) continue;
      const subset = candidates.filter((_, i) => mask & (1 << i));
      if (new Set(subset.map((c) => conflictKey(c.strong))).size !== subset.length) continue;
      if (runOf(p, advanceBps, subset.map((c) => c.strong)).firstBreach >= 0) continue;
      const plan = tighten(subset);
      if (runOf(p, advanceBps, plan).firstBreach >= 0) continue;
      const key = [plan.filter(uncertain).length, plan.filter((a) => approvalOf(a) !== 'customer').length, plan.reduce((s, a) => s + Number(a.amountMinor), 0)];
      if (!bestKey || compare(key, bestKey) < 0) { bestKey = key; bestPlan = plan; }
    }
  }

  const options = candidates.map((c) => c.strong);
  if (bestPlan) {
    const plan = result(p, advanceBps, bestPlan);
    if (!plan.hard_feasible) throw new Error('Fitting produced an unsafe plan');
    const chosen = new Set(bestPlan.map((a) => a.id));
    return { advanceBps, state: 'conditional', before, plan, candidates: [...bestPlan, ...options.filter((a) => !chosen.has(a.id))], missing };
  }

  // Nothing fully safe: add whichever action reduces the remaining funding need most, until none helps.
  const partial: FitAction[] = [];
  let current = baseScore;
  for (;;) {
    let pick: FitAction | null = null;
    let pickScore = current;
    for (const a of options) {
      if (partial.some((x) => conflictKey(x) === conflictKey(a))) continue;
      const s = scoreOf(p, advanceBps, [...partial, a]);
      if (s < pickScore) { pick = a; pickScore = s; }
    }
    if (!pick) break;
    partial.push(pick);
    current = pickScore;
  }
  const chosen = new Set(partial.map((a) => a.id));
  return { advanceBps, state: 'unresolved', before, plan: result(p, advanceBps, partial), candidates: [...partial, ...options.filter((a) => !chosen.has(a.id))], missing };
}

function popcount(x: number) { let c = 0; for (; x; x &= x - 1) c++; return c; }
function compare(a: number[], b: number[]) { for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i]; return 0; }

/* ---------- business advance policy and policy-aware recommendation ---------- */

/** Business-level advance policy. "unspecified" is not a restriction: the owner has not chosen yet. */
export type AdvancePolicy =
  | { readonly kind: 'unspecified' }
  | { readonly kind: 'flexible' }
  | { readonly kind: 'limited'; readonly maxBps: number }
  | { readonly kind: 'none' };

/** Highest advance the policy permits, in basis points. */
export const policyCapBps = (policy: AdvancePolicy) => (policy.kind === 'none' ? 0 : policy.kind === 'limited' ? Math.min(10000, Math.max(0, policy.maxBps)) : 10000);

export type Recommendation = FitSearch & {
  readonly policy: AdvancePolicy;
  /** True when the advance alone (no actions) keeps the reserve. */
  readonly termsAlone: boolean;
};

/**
 * Recommended terms within the business policy.
 * 1. The smallest whole-percent advance within the policy that keeps the reserve on its own
 *    (the maximum allowed is not assumed to be best).
 * 2. If none does, the fitting engine runs at advances across the allowed range and the plan
 *    needing the fewest and smallest changes is chosen; a fully safe plan always beats a partial one.
 */
export function recommendTerms(input: EngineInput, policy: AdvancePolicy): Recommendation {
  const p = prepare(input);
  const cap = policyCapBps(policy);
  const steps: number[] = [];
  for (let b = 0; b < cap; b += 100) steps.push(b);
  steps.push(cap);
  const alone = steps.find((b) => runOf(p, b, []).firstBreach < 0);
  if (alone !== undefined) return { ...fitOrder(input, alone), policy, termsAlone: true };

  const tries = [...new Set([...steps.filter((b) => b % 1000 === 0), cap])];
  const rank = (s: FitSearch) => {
    const moved = s.plan.actions.reduce((sum, a) => sum + Number(a.amountMinor), 0);
    return s.state === 'conditional'
      ? [0, s.plan.actions.length, s.plan.actions.filter(uncertain).length, moved, s.advanceBps]
      : [1, Number(s.plan.funding_needed?.amountMinor ?? Number.MAX_SAFE_INTEGER), s.plan.actions.length, moved, s.advanceBps];
  };
  let best: FitSearch | null = null;
  for (const b of tries) {
    const s = fitOrder(input, b);
    if (!best || compare(rank(s), rank(best)) < 0) best = s;
  }
  return { ...best!, policy, termsAlone: false };
}
