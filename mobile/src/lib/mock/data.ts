/**
 * MOCK SERVER (EXPO_PUBLIC_DATA_MODE=mock). This file stands in for the backend: the numbers
 * below are what the server would compute and return. Screens never import it; they go
 * through src/lib/api/hooks.ts, which shows these values exactly like live responses.
 * The `taka` helper only builds literal fixtures here, it is not used by app code.
 */
import { formatMoney } from '../format.ts';
import type {
  BusinessOverviewView,
  DealView,
  EvaluationResultV1,
  Member,
  OptionResult,
  Page_AuditRow_,
  Page_CashEventView_,
  Page_CustomerView_,
  Page_OfferView_,
  Page_PayeeView_,
  PreparedMessage,
  Series,
  SeriesPoint,
} from '@/lib/api/screen-types';
import type { ChargeView, SubscriptionView } from '@/lib/api/applink';

export const mockSession = { email: 'rafiq@rahmantraders.example', businessId: '00000000-0000-4000-8000-000000000001' };
export const mockRole = 'owner' as const;
export const mockAdvanceTerms = { dep_40: { amountMinor: '12000000', day: 1 }, dep_40_day8: { amountMinor: '12000000', day: 8 } } as const;

const taka = (n: number) => String(n * 100);
const cast = <T,>(v: unknown) => v as T;

const START = '2026-06-18';
const day = (n: number) => {
  const d = new Date(Date.UTC(2026, 5, 18 + n));
  return d.toISOString().slice(0, 10);
};

/** Balance in taka per day (0..30) for each fixture path. */
const baselinePath = [180000, 180000, 170000, 150000, 150000, 130000, 130000, 120000, 120000, 110000, 110000, 100000, 100000, 100000, 100000, 100000, 100000, 110000, 110000, 110000, 110000, 120000, 120000, 130000, 130000, 140000, 140000, 150000, 150000, 160000, 160000];

function candidate(deposit: number, depositDay = 1, supplierDay = 3, financing = 0): number[] {
  const out: number[] = [];
  for (let i = 0; i <= 30; i++) {
    let v = 180000;
    if (i >= depositDay) v += deposit;
    if (i >= 2) v += financing;
    if (i >= supplierDay) v -= 120000;
    if (i >= 7) v -= 90000;
    if (i >= 9) v -= 20000;
    if (i >= 30) v += 300000 - deposit - financing - (financing ? 5000 : 0);
    out.push(v);
  }
  return out;
}

function mkSeries(optionKey: string, scenario: 'base' | 'downside' | 'severe', deposit: number, depositDay = 1, supplierDay = 3, financing = 0): Series {
  const cand = candidate(deposit, depositDay, supplierDay, financing);
  const points: SeriesPoint[] = cand.map((c, i) => ({
    date: day(i),
    baseline_trough_minor: taka(baselinePath[i]),
    baseline_close_minor: taka(baselinePath[i]),
    candidate_trough_minor: taka(c - (i === depositDay ? deposit : 0) - (i === 30 ? 300000 - deposit - financing - (financing ? 5000 : 0) : 0) - (i === 2 ? financing : 0)),
    candidate_close_minor: taka(c),
    reserve_minor: taka(50000),
    effective_floor_minor: taka(50000),
  }));
  return { evaluation_id: 'ev-a104', option_key: optionKey, scenario, currency: 'BDT', exponent: 2, points };
}

const OPTIONS: readonly { key: string; pct: number; deposit: number; min: number; depositDay?: number; supplierDay?: number; financing?: number }[] = [
  { key: 'as_is', pct: 0, deposit: 0, min: -50000 },
  { key: 'dep_10', pct: 10, deposit: 30000, min: -20000 },
  { key: 'dep_20', pct: 20, deposit: 60000, min: 10000 },
  { key: 'dep_30', pct: 30, deposit: 90000, min: 40000 },
  { key: 'dep_40', pct: 40, deposit: 120000, min: 70000 },
  { key: 'dep_40_day8', pct: 40, deposit: 120000, depositDay: 8, min: -30000 },
  { key: 'supplier_29', pct: 0, deposit: 0, supplierDay: 29, min: -50000 },
  { key: 'financing', pct: 0, deposit: 0, financing: 120000, min: 70000 },
];

function mkOption(o: (typeof OPTIONS)[number], rank: number | null): OptionResult {
  const cash = mkSeries(o.key, 'base', o.deposit, o.depositDay, o.supplierDay, o.financing).points.map((point) => parseInt(point.candidate_trough_minor, 10) / 100);
  const breaches = cash.flatMap((balance, i) => {
    if (balance >= 50000 || (i > 0 && cash[i - 1] < 50000)) return [];
    const recovered = cash.findIndex((value, j) => j > i && value >= 50000);
    const end = recovered < 0 ? cash.length - 1 : recovered - 1;
    return [{ start_date: day(i), end_date: day(end), worst_headroom_minor: taka(Math.min(...cash.slice(i, end + 1)) - 50000) }];
  });
  return cast<OptionResult>({
    option_key: o.key,
    rank,
    parameters: { kind: 'accept', deposit_pct: o.pct, extension: { days: o.supplierDay ? o.supplierDay - 3 : 0, surcharge_bps: 0 }, eligible_cost_keys: o.supplierDay ? ['cost-1'] : [], offer_id: o.financing ? 'demo-loan' : null, draw_minor: taka(o.financing ?? 0) },
    base_incremental_profit_minor: taka(60000),
    financing_cost_minor: taka(o.financing ? 5000 : 0),
    borrowed_minor: taka(o.financing ?? 0),
    profit_given_up_minor: '0',
    scenarios: (['base', 'downside', 'severe'] as const).map((s) => ({
      scenario: s,
      lowest_balance_minor: taka(o.min),
      lowest_headroom_minor: taka(o.min - 50000),
      first_breach_date: breaches.length ? breaches[0].start_date : null,
      breaches,
      inherited_baseline_breaches: [],
      hard_feasible: o.min >= 50000,
      meets_target: o.min >= 50000,
    })),
    tolerance: { status: 'first_failure', observed_safe_days: 5, first_failure_days: 8, scan_cap_days: 60 },
    hard_feasible: o.min >= 50000,
    meets_target: o.min >= 50000,
  });
}

export const mockOptions = OPTIONS.map((o) => mkOption(o, o.key === 'dep_40' ? 1 : null));
export const mockAsIs = mockOptions[0];
export const mockRecommended = mockOptions[4];

export function mockSeriesFor(optionKey: string, scenario: 'base' | 'downside' | 'severe'): Series {
  const o = OPTIONS.find((x) => x.key === optionKey) ?? OPTIONS[0];
  return mkSeries(o.key, scenario, o.deposit, o.depositDay, o.supplierDay, o.financing);
}

export const mockCashFlow: Series = { ...mkSeries('baseline', 'base', 120000), evaluation_id: null };

export function mockEvaluation(dealId: string): EvaluationResultV1 {
  return cast<EvaluationResultV1>({
    schema_version: 'evaluation.v1',
    id: 'ev-a104',
    business_id: mockSession.businessId,
    deal_id: dealId,
    snapshot_id: 'snap-1',
    input_version: 1,
    financial_revision: 1,
    snapshot_hash: 'mock',
    reference_input_hash: 'mock',
    calculator_version: 'mock',
    start_date: START,
    evaluated_at: `${START}T10:30:00Z`,
    decision: 'accept_with_changes',
    reason_codes: ['RESERVE_BREACH_AS_IS'],
    baseline: (['base', 'downside', 'severe'] as const).map((scenario) => ({ scenario, lowest_balance_minor: taka(100000), lowest_headroom_minor: taka(50000), first_breach_date: null, breaches: [], inherited_baseline_breaches: [], hard_feasible: true, meets_target: true })),
    as_is: mockAsIs,
    ranked_candidates: [mockRecommended],
    option_catalogue: mockOptions,
    recommended_option_key: 'dep_40',
    summary_scope: 'recommended_base',
    assumptions: [],
    coverage_through: day(30),
    coverage_gaps: [],
    voi_questions: [],
    sensitivity: [],
    alerts: [],
    is_stale: false,
    stale_reasons: [],
    allowed_actions: ['prepare_bundle', 'whatif'],
  });
}

export function draftSeries(deal: DealView): Series {
  const start = new Date(deal.start_date + 'T00:00:00Z');
  const opening = BigInt(deal.opening_cash_minor ?? '0');
  const reserve = deal.inputs.reserve_minor ?? '0';
  let balance = opening;

  const points = Array.from({ length: 31 }, (_, offset) => {
    const date = new Date(start);
    date.setUTCDate(start.getUTCDate() + offset);
    const iso = date.toISOString().slice(0, 10);
    const before = balance;
    for (const cost of deal.inputs.costs) {
      if (cost.event_date === iso) balance -= BigInt(cost.amount_minor);
    }
    const trough = balance < before ? balance : before;
    if (offset === deal.inputs.payment_days) balance += BigInt(deal.order_value_minor ?? '0');
    return { date: iso, baseline_trough_minor: String(opening), baseline_close_minor: String(opening), candidate_trough_minor: String(trough), candidate_close_minor: String(balance), reserve_minor: reserve, effective_floor_minor: reserve };
  });
  return { evaluation_id: deal.live_evaluation_id, option_key: 'as_is', scenario: 'base', currency: deal.currency, exponent: 2, points };
}

export function evaluateDraft(deal: DealView): EvaluationResultV1 {
  const { points } = draftSeries(deal);
  const reserve = BigInt(deal.inputs.reserve_minor ?? '0');
  const summarize = (column: 'baseline_trough_minor' | 'candidate_trough_minor') => {
    const minimum = points.reduce((lowest, point) => BigInt(point[column]) < lowest ? BigInt(point[column]) : lowest, BigInt(points[0][column]));
    const firstBreach = points.find((point) => BigInt(point[column]) < reserve);
    return { scenario: 'base' as const, lowest_balance_minor: String(minimum), lowest_headroom_minor: String(minimum - reserve), first_breach_date: firstBreach?.date ?? null, breaches: [], inherited_baseline_breaches: [], hard_feasible: !firstBreach, meets_target: !firstBreach };
  };
  const base = summarize('candidate_trough_minor');
  const asIs = { ...mockAsIs, scenarios: [base], hard_feasible: base.hard_feasible, meets_target: base.meets_target };
  return {
    ...mockEvaluation(deal.id),
    id: deal.live_evaluation_id ?? `ev-${deal.id}`,
    start_date: deal.start_date,
    evaluated_at: new Date().toISOString(),
    decision: base.hard_feasible ? 'accept_as_is' : 'decline_or_renegotiate',
    reason_codes: base.hard_feasible ? [] : ['RESERVE_BREACH_AS_IS'],
    baseline: [summarize('baseline_trough_minor')],
    as_is: asIs,
    ranked_candidates: [],
    option_catalogue: [asIs],
    recommended_option_key: null,
    summary_scope: 'as_is_base',
    allowed_actions: ['whatif'],
  };
}

const customerNames = {
  'cu-1': 'Rahman Traders',
  'cu-2': 'Mitali Enterprise',
  'cu-3': 'Noor Builders',
  'cu-4': 'Sarker Foods',
  'cu-5': 'Karim Garments',
  'cu-6': 'Noor Fabrics',
};

/** A synthetic supplier cost for a demo order (same shape as an order created in the app). */
const supplierCost = (dealId: string, date: string, amount: number, key = 'cost-1') => ({
  event_id: null, cost_key: key, event_date: date, amount_minor: taka(amount), kind: 'supplier_payment' as const,
  is_deferrable: false, incremental: true, nonincremental_reason: null, invoice_ref: null, payee_id: null,
  original_obligation_id: `${dealId}-${key}`,
  evidence: [{ document_id: null, content_hash: null, candidate_id: null, confirmed_field_id: null, source_role: 'other' as const, page: null, quote: null, manual_attestation: 'Synthetic demo order', override_reason: null }],
});

const deal = (id: string, ref: string, status: DealView['status'], value: number, customerId: keyof typeof customerNames,
  extra: { delivery?: string; costs?: unknown[] } = {}): DealView =>
  cast<DealView>({
    id,
    public_ref: ref,
    status,
    version: 1,
    input_version: 1,
    financial_revision: 1,
    currency: 'BDT',
    exponent: 2,
    start_date: START,
    opening_cash_minor: taka(180000),
    order_value_minor: taka(value),
    inputs: { opening_cash_minor: taka(180000), reserve_minor: taka(50000), order_value_minor: taka(value), order_date: START, invoice_date: null, delivery_date: extra.delivery ?? null, payment_basis: 'invoice', payment_days: 30, customer_id: customerId, constraints_id: 'co-1', costs: extra.costs ?? [] },
    live_evaluation_id: id === 'deal-a104' ? 'ev-a104' : (status === 'awaiting_confirm' ? null : `ev-${id}`),
    is_stale: false,
    findings: status === 'awaiting_confirm' ? [{ code: 'COVERAGE_GAP', field: 'costs', message: 'Cost coverage is incomplete.', blocking: false, resolution: 'acknowledge_coverage' }] : [],
    allowed_actions: status === 'awaiting_confirm' ? ['review', 'confirm'] : status === 'awaiting_approval' ? ['prepare_bundle', 'whatif', 'approve'] : ['whatif'],
  });

export const mockDeals: DealView[] = [
  deal('deal-a104', 'A104', 'awaiting_approval', 300000, 'cu-1', { delivery: day(2) }),
  deal('deal-a102', 'A102', 'awaiting_reply', 185000, 'cu-2', { delivery: day(20) }),
  deal('deal-a098', 'A098', 'committed', 240000, 'cu-3'),
  deal('deal-a091', 'A091', 'awaiting_confirm', 90000, 'cu-4'),
  // Safe as-is: one ৳45,000 supplier payment keeps cash well above the reserve.
  deal('deal-a110', 'A110', 'awaiting_approval', 150000, 'cu-5', { delivery: '2026-07-12', costs: [supplierCost('deal-a110', day(5), 45000)] }),
  // Risky: ৳3,00,000 of fabric is paid on the order date, before any customer money can arrive, so no payment plan makes it safe.
  deal('deal-a112', 'A112', 'awaiting_approval', 600000, 'cu-6', { delivery: '2026-07-30',
    costs: [supplierCost('deal-a112', START, 300000), supplierCost('deal-a112', day(3), 130000, 'cost-2')] }),
];

export const mockOverview = cast<BusinessOverviewView>({
  schema_version: 'overview.v1',
  business_id: mockSession.businessId,
  primary_currency: 'BDT',
  as_of: `${START}T10:41:00Z`,
  reserve_floor_minor: taka(50000),
  kpis: {
    total_balance_minor: taka(180000),
    total_balance_change_pct: 0,
    volume_30d_minor: taka(815000),
    volume_30d_change_pct: 0,
    total_orders_tested: 4,
    pending_reviews_count: 1,
    pending_reviews_change_pct: 0,
    protected_headroom_minor: taka(130000),
    protected_headroom_status: 'safe',
    protected_headroom_change_pct: 0,
  },
  cashflow: { total_inflow_minor: taka(300000), total_outflow_minor: taka(230000), total_net_minor: taka(70000), timeline: [] },
  delay_sensitivity: [
    { delay_days: 0, label: '0', projected_trough_minor: taka(70000), reserve_floor_minor: taka(50000), status: 'safe', recommendation: 'অগ্রিম একটু বাড়ালে অর্ডারটি নিরাপদ হতে পারে।' },
    { delay_days: 7, label: '7', projected_trough_minor: taka(-30000), reserve_floor_minor: taka(50000), status: 'breach', recommendation: 'বেতন দেওয়ার আগেই অগ্রিম নেওয়ার চেষ্টা করুন।' },
  ],
  verdict_distribution: { feasible_as_is_pct: 25, deposit_required_pct: 50, split_milestones_pct: 0, financing_needed_pct: 25, feasible_as_is_count: 1, deposit_required_count: 2, split_milestones_count: 0, financing_needed_count: 1 },
  recent_settlements: [
    { id: 's0', deal_id: 'deal-a110', customer_name: customerNames['cu-5'], public_ref: 'A110', order_no: null, amount_minor: taka(150000), terms: '', status: 'safe', status_label: 'Safe', evaluated_at: `${START}T11:00:00Z` },
    { id: 's1', deal_id: 'deal-a104', customer_name: customerNames['cu-1'], public_ref: 'A104', order_no: null, amount_minor: taka(300000), terms: '', status: 'deposit', status_label: 'Accept with changes', evaluated_at: `${START}T10:30:00Z` },
    { id: 's5', deal_id: 'deal-a112', customer_name: customerNames['cu-6'], public_ref: 'A112', order_no: null, amount_minor: taka(600000), terms: '', status: 'declined', status_label: 'Risky', evaluated_at: `${START}T10:00:00Z` },
    { id: 's2', deal_id: 'deal-a102', customer_name: customerNames['cu-2'], public_ref: 'A102', order_no: null, amount_minor: taka(185000), terms: '', status: 'deposit', status_label: 'Offer sent', evaluated_at: `${START}T09:00:00Z` },
    { id: 's3', deal_id: 'deal-a098', customer_name: customerNames['cu-3'], public_ref: 'A098', order_no: null, amount_minor: taka(240000), terms: '', status: 'safe', status_label: 'Acknowledged', evaluated_at: `${START}T08:00:00Z` },
    { id: 's4', deal_id: 'deal-a091', customer_name: customerNames['cu-4'], public_ref: 'A091', order_no: null, amount_minor: taka(90000), terms: '', status: 'declined', status_label: 'Needs review', evaluated_at: `${START}T07:00:00Z` },
  ],
  currency_balances: [],
  data_warnings: [],
});

export function prepareDraftMessages(
  deal: DealView, result: EvaluationResultV1, buyer?: { id: string; name: string; version: number },
): PreparedMessage[] {
  if (!buyer || buyer.id !== deal.inputs.customer_id || result.deal_id !== deal.id ||
      result.id !== deal.live_evaluation_id || !result.as_is.hard_feasible ||
      deal.inputs.payment_basis !== 'order' || deal.inputs.payment_days == null) return [];
  const revisionKey = `demo-${deal.id}-${result.evaluated_at}`;
  const amount = formatMoney(deal.order_value_minor, deal.currency);
  const body = `${deal.public_ref} · ${buyer.name}: ${amount}, payable ${deal.inputs.payment_days} days from ${deal.start_date}.`;
  return [{
    identity: {
      message_id: revisionKey, business_id: result.business_id, deal_id: deal.id, evaluation_id: result.id,
      snapshot_id: result.snapshot_id, snapshot_hash: result.snapshot_hash, input_version: result.input_version,
      financial_revision: result.financial_revision, option: result.as_is, party_id: buyer.id, party_role: 'customer',
      party_version: buyer.version, recipient: buyer.name, channel: 'email', subject: deal.public_ref, body,
      terms_hash: revisionKey, previous_message_id: null, revision: 1, created_by: 'mock-template',
      created_at: result.evaluated_at, expires_at: new Date(Date.parse(result.evaluated_at) + 86_400_000).toISOString(), sandbox: true,
    },
    preparation_hash: revisionKey, provenance: 'template', reviewed: false, is_stale: deal.is_stale || result.is_stale,
    blockers: [], edit_sentences: [],
  }];
}

export const mockMessages: PreparedMessage[] = [
  cast<PreparedMessage>({
    identity: {
      message_id: 'msg-1',
      business_id: mockSession.businessId,
      deal_id: 'deal-a104',
      evaluation_id: 'ev-a104',
      snapshot_id: 'snap-1',
      snapshot_hash: 'mock',
      input_version: 1,
      financial_revision: 1,
      option: mockRecommended,
      party_id: 'cu-1',
      party_role: 'customer',
      party_version: 1,
      recipient: 'Rahman Traders',
      channel: 'email',
      subject: 'A104',
      body: 'OrderFit A104: ১ম দিনে ৳1,20,000 অগ্রিম ও ৩০তম দিনে বাকি ৳1,80,000। নমুনা উত্তর: ACK A104V2।',
      terms_hash: 'mock',
      previous_message_id: null,
      revision: 2,
      created_by: 'u1',
      created_at: `${START}T10:20:00Z`,
      expires_at: `${day(0)}T17:59:00Z`,
      sandbox: true,
    },
    preparation_hash: 'prep-1',
    provenance: 'template',
    reviewed: false,
    is_stale: false,
    blockers: [],
    edit_sentences: [],
  }),
];

export const mockCashEvents = cast<Page_CashEventView_>({
  items: [
    { id: 'ce1', version: 1, financial_revision: 1, voided_at: null, event: { deal_id: 'deal-a104', event_date: day(1), amount_minor: taka(120000), direction: 'in', kind: 'order_deposit', certainty: 'expected', description: 'অগ্রিম পাওয়ার কথা', invoice_ref: null, is_deferrable: false, incremental: true, customer_id: 'cu-1', payee_id: null } },
    { id: 'ce2', version: 1, financial_revision: 1, voided_at: null, event: { deal_id: 'deal-a104', event_date: day(3), amount_minor: taka(120000), direction: 'out', kind: 'supplier_payment', certainty: 'expected', description: 'মালামাল', invoice_ref: null, is_deferrable: false, incremental: true, customer_id: null, payee_id: null } },
    { id: 'ce3', version: 1, financial_revision: 1, voided_at: null, event: { deal_id: 'deal-a104', event_date: day(7), amount_minor: taka(90000), direction: 'out', kind: 'payroll', certainty: 'expected', description: 'বেতন', invoice_ref: null, is_deferrable: false, incremental: false, customer_id: null, payee_id: null } },
    { id: 'ce4', version: 1, financial_revision: 1, voided_at: null, event: { deal_id: 'deal-a104', event_date: day(9), amount_minor: taka(20000), direction: 'out', kind: 'ap_payment', certainty: 'expected', description: 'বকেয়া', invoice_ref: null, is_deferrable: false, incremental: false, customer_id: null, payee_id: null } },
    { id: 'ce5', version: 1, financial_revision: 1, voided_at: null, event: { deal_id: 'deal-a104', event_date: day(30), amount_minor: taka(180000), direction: 'in', kind: 'order_final_receipt', certainty: 'expected', description: 'বাকি টাকা', invoice_ref: null, is_deferrable: false, incremental: true, customer_id: 'cu-1', payee_id: null } },
  ],
  next_cursor: null,
});

/**
 * DEMO open items used only by Order fitting (not shown on other screens), so the fitting
 * engine has real levers to show. Every date is after A104's lowest day, so all existing
 * balances, verdicts and charts stay exactly as before.
 * - Two customer invoices still owed (expected, not yet received).
 * - The A104 fabric payment (ce2) may be paid later: the existing "supplier terms" option
 *   (supplier_29) already allows up to 26 days; part payment allowed.
 * - The A104 production plan lets the second fabric lot (up to ৳40,000) be bought by day 14,
 *   a week before delivery on day 21.
 */
export const mockFittingData: Record<string, {
  openInvoices: { id: string; customer_id: string; invoice_ref: string; amount_minor: string; expected_date: string }[];
  supplierTerms: { flow_key: string; max_delay_days: number; partial: boolean; payee_id?: string }[];
  production: { flow_key: string; max_stage_minor: string; latest_date: string; delivery_date: string; reason: string }[];
  workMilestones: { key: string; date: string; label: string; max_bps: number }[];
}> = {
  'deal-a104': {
    openInvoices: [
      { id: 'inv-0412', customer_id: 'cu-2', invoice_ref: 'INV-0412', amount_minor: taka(40000), expected_date: day(12) },
      { id: 'inv-0398', customer_id: 'cu-3', invoice_ref: 'INV-0398', amount_minor: taka(60000), expected_date: day(20) },
    ],
    supplierTerms: [{ flow_key: 'ce2', max_delay_days: 26, partial: true, payee_id: 'pa-1' }],
    production: [{ flow_key: 'ce2', max_stage_minor: taka(40000), latest_date: day(14), delivery_date: day(21), reason: 'Second fabric lot is needed only for the second production stage' }],
    workMilestones: [],
  },
};

export const mockBaseline = { opening_cash_minor: taka(180000), opening_date: START, coverage_through: day(30) };

export const mockConstraints = [{ id: 'co-1', reserve_minor: taka(50000), is_default: true, version: 1, financial_revision: 1 }];

export const mockMembers: Member[] = [
  { user_id: 'u1', email: 'rafiq@rahmantraders.example', full_name: 'রফিক আহমেদ', role: 'owner', version: 1, revoked_at: null },
  { user_id: 'u2', email: 'nasrin@rahmantraders.example', full_name: 'Nasrin Akter', role: 'viewer', version: 1, revoked_at: null },
  { user_id: 'u3', email: 'risk@rahmantraders.example', full_name: 'Demo Risk Officer', role: 'risk_officer', version: 1, revoked_at: null },
  { user_id: 'u4', email: 'sales@rahmantraders.example', full_name: 'Demo Commercial Lead', role: 'commercial_lead', version: 1, revoked_at: null },
  { user_id: 'u5', email: 'audit@rahmantraders.example', full_name: 'Demo Auditor', role: 'auditor', version: 1, revoked_at: null },
];

export const mockCustomers = cast<Page_CustomerView_>({
  items: Object.entries(customerNames).map(([id, name]) => ({ id, version: 1, financial_revision: 1, archived_at: null, customer: { name, known_domains: [], red_flags: [] } })),
  next_cursor: null,
});
export const mockPayees = cast<Page_PayeeView_>({
  items: [{ id: 'pa-1', version: 1, financial_revision: 1, archived_at: null, payee: { name: 'Dhaka Fabrics Ltd' } }],
  next_cursor: null,
});
export const mockOffers = cast<Page_OfferView_>({
  items: [{ id: 'of-1', version: 1, name: 'Illustrative term loan', kind: 'term_loan', status: 'active', terms: null, supported: false, unavailable_reason: 'Synthetic illustration', financial_revision: 1, archived_at: null }],
  next_cursor: null,
});
export const mockAudit = cast<Page_AuditRow_>({
  items: [
    { id: 'au2', sequence: '2', canonical_text: 'message.prepared A104', previous_hash: 'a1', row_hash: 'b2' },
    { id: 'au1', sequence: '1', canonical_text: 'deal.created A104', previous_hash: null, row_hash: 'a1' },
  ],
  next_cursor: null,
});

export const mockSubscription: SubscriptionView = {
  state: 'NOT_LINKED',
  msisdn_display: null,
  plan: { name: 'Starter', amount_bdt: 'TBD', frequency: 'monthly' },
  confirmed_at: null,
  cancel_available: false,
  signup_available: false,
  sms_available: false,
  signup_terms: null,
  otp_attempt: null,
};
export const mockLinkedSubscription: SubscriptionView = {
  ...mockSubscription,
  cancel_available: true,
  state: 'REGISTERED',
  msisdn_display: '88017•••••678',
  plan: { name: 'Starter', amount_bdt: 'TBD', frequency: 'monthly' },
  confirmed_at: `${START}T10:00:00Z`,
};
export const mockCharge = (state: ChargeView['state']): ChargeView => ({ charge_id: 'ch-1', state, amount_bdt: 'TBD', purpose: 'plan' });
