import assert from 'node:assert/strict';

import { mockCashEvents, mockCustomers, mockDeals, mockEvaluation, mockFittingData, mockPayees, mockSeriesFor } from '../src/lib/mock/data.ts';
import { dateOfDay, differenceMinor, engineInputFor, evaluatePlan, fitOrder, parsePercent, policyCapBps, quoteTerms, recommendTerms } from '../src/lib/mock/order-fitting.ts';

const taka = (n) => String(n * 100);
const day = (n) => dateOfDay('2026-06-18', n);
const deal = mockDeals.find((d) => d.id === 'deal-a104');
const names = {
  customers: Object.fromEntries(mockCustomers.items.map((c) => [c.id, c.customer.name])),
  payees: Object.fromEntries(mockPayees.items.map((p) => [p.id, p.payee.name])),
};
const demo = mockFittingData['deal-a104'];
const empty = { openInvoices: [], supplierTerms: [], production: [], workMilestones: [] };
const build = (source, d = deal) => {
  const built = engineInputFor({ deal: d, evaluation: mockEvaluation(d.id), businessEvents: mockCashEvents.items, comparison: mockSeriesFor('as_is', 'base').points, source, names });
  assert.ok(built.ok, JSON.stringify(built));
  return built.input;
};
const inflowTotal = (r) => r.flows.filter((f) => f.direction === 'in').reduce((s, f) => s + BigInt(f.amountMinor), 0n);
const outflowTotal = (r) => r.flows.filter((f) => f.direction === 'out').reduce((s, f) => s + BigInt(f.amountMinor), 0n);
const checkPlan = (s, bps) => {
  assert.equal(s.advanceBps, bps);
  for (const r of [s.before, s.plan]) {
    assert.equal(r.advanceBps, bps, 'advance percentage never changes');
    const advance = r.payments.find((p) => p.key === 'advance');
    if (bps > 0) assert.equal(advance.amountMinor, quoteTerms(deal.order_value_minor, bps).advanceMinor);
    assert.equal(r.payments.reduce((sum, p) => sum + BigInt(p.amountMinor), 0n), BigInt(deal.order_value_minor), 'payments sum to the order value');
    // Moving money never creates or loses it: same totals in and out as before any action.
    assert.equal(inflowTotal(r), inflowTotal(s.before));
    assert.equal(outflowTotal(r), outflowTotal(s.before));
  }
  const again = evaluatePlan(build(currentSource), bps, s.plan.actions);
  assert.ok(again.ok);
  assert.equal(again.result.hard_feasible, s.plan.hard_feasible, 'plan verdict re-checked by simulation');
};
let currentSource;

// --- Preservation: without open items the engine reproduces the existing A104 series exactly. ---
currentSource = empty;
for (const [key, bps] of [['as_is', 0], ['dep_10', 1000], ['dep_20', 2000], ['dep_30', 3000], ['dep_40', 4000]]) {
  const r = evaluatePlan(build(empty), bps, []).result;
  r.series.points.forEach((p, i) => assert.deepEqual(p, mockSeriesFor(key, 'base').points[i], `${key} ${p.date}`));
}
// The demo open items are all after the low point: existing lowest balances are unchanged.
for (const [key, bps] of [['dep_10', 1000], ['dep_40', 4000]]) {
  assert.equal(fitOrder(build(demo), bps).before.lowest_balance_minor, mockSeriesFor(key, 'base').points.reduce((m, p) => (BigInt(p.candidate_trough_minor) < BigInt(m) ? p.candidate_trough_minor : m), taka(999999)));
}

// --- Funding gap diagnostics at a fixed 10% advance. ---
currentSource = demo;
const ten = fitOrder(build(demo), 1000);
assert.equal(ten.before.lowest_balance_minor, taka(-20000));
assert.equal(ten.before.funding_gap_minor, taka(70000));
assert.equal(ten.before.first_breach_date, day(7));
assert.equal(ten.before.first_negative_date, day(9));
assert.equal(ten.before.shortage_days, 14);
assert.equal(ten.before.days_below_reserve, 14);
// Days below the reserve count only breach days, not recovered days in between.
const dip = (key, d, amount, direction) => ({ key, date: day(d), direction, amountMinor: String(amount), kind: 'other', label: null, counterparty: null, invoiceRef: null, orderCost: false, receivable: false });
const twoDips = evaluatePlan({ ...build(empty), openingMinor: '100', reserveMinor: '50', orderValueMinor: '100', paymentDay: 30, flows: [dip('a', 2, 60, 'out'), dip('b', 3, 60, 'in'), dip('c', 5, 60, 'out'), dip('d', 6, 60, 'in')] }, 0, []).result;
assert.equal(twoDips.shortage_days, 5);
assert.equal(twoDips.days_below_reserve, 4);
assert.equal(twoDips.first_breach_date, day(2));
assert.equal(twoDips.recovered_date, day(7));
assert.equal(ten.before.recovered_date, day(21));
assert.deepEqual(ten.before.causes.map((c) => c.key), ['ce2', 'ce3', 'ce4']);
checkPlan(ten, 1000);

// --- Supplier deferral that would cause a later shortage is not proposed. ---
assert.equal(ten.state, 'conditional');
assert.deepEqual(ten.plan.actions.map((a) => [a.kind, a.flowKey, a.amountMinor, a.toDate]), [['defer_supplier', 'ce2', taka(72000), day(21)]]);
const tooEarly = evaluatePlan(build(demo), 1000, [{ ...ten.plan.actions[0], toDate: day(20) }]).result;
assert.equal(tooEarly.hard_feasible, false, 'paying on day 20 breaches before the day-20 receipt (outflows first)');
assert.equal(tooEarly.first_breach_date, day(20));
assert.equal(ten.plan.lowest_balance_minor, taka(52000));

// --- 10% with sufficient existing receivables. ---
currentSource = { ...empty, openInvoices: demo.openInvoices };
const receivablesOnly = fitOrder(build(currentSource), 1000);
assert.equal(receivablesOnly.state, 'conditional');
assert.deepEqual(receivablesOnly.plan.actions.map((a) => [a.kind, a.flowKey, a.toDate]).sort(), [['collect_receivable', 'inv-0398', day(6)], ['collect_receivable', 'inv-0412', day(8)]]);
// Receivables already in the baseline are moved, not added: each invoice appears once, on its new date.
for (const key of ['inv-0412', 'inv-0398']) {
  assert.equal(receivablesOnly.plan.flows.filter((f) => f.key.startsWith(key)).length, 1);
  assert.equal(receivablesOnly.plan.flows.find((f) => f.key.startsWith(key)).date, key === 'inv-0398' ? day(6) : day(8));
}
assert.deepEqual(receivablesOnly.missing, ['NO_SUPPLIER_TERMS', 'NO_PRODUCTION_PLAN', 'NO_WORK_MILESTONES']);
checkPlan(receivablesOnly, 1000);

// --- 10% needing several actions (no supplier deferral available). ---
currentSource = { ...demo, supplierTerms: [] };
const multi = fitOrder(build(currentSource), 1000);
assert.equal(multi.state, 'conditional');
assert.ok(multi.plan.actions.length >= 2, JSON.stringify(multi.plan.actions));
assert.ok(multi.plan.actions.every((a) => a.kind !== 'defer_supplier'));
assert.ok(multi.plan.actions.filter((a) => a.kind === 'stage_production').every((a) => a.toDate <= day(14) && Number(a.amountMinor) <= Number(taka(40000))));
checkPlan(multi, 1000);

// --- 20% with no corrective action needed (business with more opening cash). ---
currentSource = demo;
const richer = { ...deal, opening_cash_minor: taka(250000), inputs: { ...deal.inputs, opening_cash_minor: taka(250000) } };
const twenty = fitOrder(build(demo, richer), 2000);
assert.equal(twenty.state, 'safe_current');
assert.equal(twenty.plan.actions.length, 0);
assert.equal(twenty.candidates.length, 0);

// --- Insufficient receivables and no flexible expenses: partial actions + funding still needed. ---
currentSource = { ...empty, openInvoices: [{ id: 'inv-small', customer_id: 'cu-4', invoice_ref: 'INV-0001', amount_minor: taka(10000), expected_date: day(20) }] };
const short = fitOrder(build(currentSource), 1000);
assert.equal(short.state, 'unresolved');
assert.deepEqual(short.plan.actions.map((a) => a.flowKey), ['inv-small']);
assert.equal(short.plan.hard_feasible, false);
assert.deepEqual(short.plan.funding_needed, { amountMinor: taka(60000), byDate: day(6) });
const funded = evaluatePlan(build(currentSource), 1000, short.plan.actions).result;
assert.deepEqual(funded.funding_needed, short.plan.funding_needed);
checkPlan(short, 1000);

// --- No feasible plan at all: opening cash already below the reserve. ---
const broke = { ...deal, opening_cash_minor: taka(40000), inputs: { ...deal.inputs, opening_cash_minor: taka(40000) } };
currentSource = demo;
const none = fitOrder(build(demo, broke), 1000);
assert.equal(none.state, 'unresolved');
assert.equal(none.plan.opening_below_reserve, true);
assert.deepEqual(none.plan.funding_needed, { amountMinor: null, byDate: null });

// --- Missing financial data. ---
const noReserve = engineInputFor({ deal: { ...deal, inputs: { ...deal.inputs, reserve_minor: null } }, evaluation: mockEvaluation(deal.id), businessEvents: [], comparison: [], source: null, names });
assert.deepEqual(noReserve, { ok: false, missing: ['reserve'] });

// --- Only what the data allows; same-day rule; conflicts. ---
const input = build(demo);
const collect = { kind: 'collect_receivable', id: 'collect:inv-0412', flowKey: 'inv-0412', amountMinor: taka(40000), fromDate: day(12), toDate: day(7) };
assert.equal(evaluatePlan(input, 1000, [collect]).result.first_breach_date, day(7), 'money in on the payroll day arrives after payroll');
assert.equal(evaluatePlan(input, 1000, [{ ...collect, toDate: day(13) }]).error, 'INVALID_ACTION', 'collection must be earlier');
assert.equal(evaluatePlan(input, 1000, [{ ...collect, flowKey: 'ce3', id: 'x' }]).error, 'INVALID_ACTION', 'payroll is not a receivable');
const defer = { kind: 'defer_supplier', id: 'defer:ce2', flowKey: 'ce2', amountMinor: taka(72000), totalMinor: taka(120000), fromDate: day(3), toDate: day(21) };
assert.equal(evaluatePlan(input, 1000, [{ ...defer, toDate: day(30) }]).error, 'INVALID_ACTION', 'beyond the allowed 26 days');
assert.equal(evaluatePlan(input, 1000, [{ ...defer, flowKey: 'ce3', id: 'y' }]).error, 'INVALID_ACTION', 'salaries are never deferred');
const stage = { kind: 'stage_production', id: 'stage:ce2', flowKey: 'ce2', amountMinor: taka(40000), totalMinor: taka(120000), fromDate: day(3), toDate: day(15), deliveryDate: day(21) };
assert.equal(evaluatePlan(input, 1000, [stage]).error, 'INVALID_ACTION', 'staging after the plan allows');
assert.equal(evaluatePlan(input, 1000, [{ ...stage, amountMinor: taka(50000), toDate: day(14) }]).error, 'INVALID_ACTION', 'more than the stageable amount');
assert.equal(evaluatePlan(input, 1000, [defer, { ...stage, toDate: day(14) }]).error, 'CONFLICTING_ACTIONS');
assert.equal(evaluatePlan(input, 10001, []).error, 'INVALID_PERCENT');
// A deferred bill stays in the projection, inside the horizon.
const deferred = evaluatePlan(input, 1000, [defer]).result;
assert.deepEqual(deferred.flows.filter((f) => f.key.startsWith('ce2')).map((f) => [f.date, f.amountMinor]), [[day(3), taka(48000)], [day(21), taka(72000)]]);

// --- Percent parsing and rounding. ---
assert.deepEqual(parsePercent('23.5'), { ok: true, bps: 2350 });
assert.equal(parsePercent('101').ok, false);
assert.equal(parsePercent('1.234').ok, false);
for (const [order, bps] of [['100001', 3333], ['7', 5000], ['30000000', 4500]]) {
  const q = quoteTerms(order, bps);
  assert.equal(BigInt(q.advanceMinor) + BigInt(q.remainingMinor), BigInt(order));
}

// --- Policy-aware recommendations. ---
const demoInput = build(demo);
const flexible = recommendTerms(demoInput, { kind: 'flexible' });
assert.equal(flexible.termsAlone, true);
assert.equal(flexible.advanceBps, 3400, 'smallest advance that is safe on its own, not the maximum');
assert.equal(flexible.state, 'safe_current');
assert.equal(runLowest(demoInput, 3300) < 5000000, true, '33% is not enough on its own');
const unset = recommendTerms(demoInput, { kind: 'unspecified' });
assert.equal(unset.advanceBps, flexible.advanceBps, 'an unset policy applies no limit');
for (const maxBps of [1000, 3000, 2500]) {
  const limited = recommendTerms(demoInput, { kind: 'limited', maxBps });
  assert.ok(limited.advanceBps <= maxBps, `recommendation within ${maxBps}`);
  assert.equal(limited.plan.advanceBps, limited.advanceBps, 'plan, chart and verdict share the recommended advance');
  assert.equal(limited.plan.series.points.length > 0, true);
  assert.equal(limited.state, 'conditional');
  assert.equal(evaluatePlan(demoInput, limited.advanceBps, limited.plan.actions).result.hard_feasible, true);
}
const recTen = recommendTerms(demoInput, { kind: 'limited', maxBps: 1000 });
assert.equal(recTen.advanceBps, 1000);
assert.deepEqual(recTen.plan.actions.map((a) => [a.kind, a.amountMinor]), [['defer_supplier', taka(72000)]]);
const noAdvance = recommendTerms(demoInput, { kind: 'none' });
assert.equal(noAdvance.advanceBps, 0);
assert.equal(noAdvance.plan.payments.some((p) => p.key === 'advance'), false);
assert.notEqual(noAdvance.advanceBps, flexible.advanceBps, 'flexible and no-advance differ');
assert.deepEqual([policyCapBps({ kind: 'none' }), policyCapBps({ kind: 'limited', maxBps: 1000 }), policyCapBps({ kind: 'flexible' }), policyCapBps({ kind: 'unspecified' })], [0, 1000, 10000, 10000]);
// No feasible plan within a strict policy: partial actions and the remaining gap.
const strict = recommendTerms(build({ ...empty, openInvoices: [{ id: 'inv-small', customer_id: 'cu-4', invoice_ref: 'INV-0001', amount_minor: taka(10000), expected_date: day(20) }] }), { kind: 'none' });
assert.equal(strict.state, 'unresolved');
assert.equal(strict.advanceBps, 0);
assert.ok(strict.plan.funding_needed?.amountMinor);
function runLowest(input, bps) { return Number(evaluatePlan(input, bps, []).result.lowest_balance_minor); }

// Cash improvement = fitted lowest − original lowest (e.g. ৳52,000 − (−৳50,000) = ৳1,02,000).
assert.equal(differenceMinor(taka(52000), taka(-50000)), taka(102000));
assert.equal(differenceMinor(taka(-20000), taka(-50000)), taka(30000));
assert.equal(differenceMinor(taka(1000), taka(5000)), taka(-4000));

console.log('Order fitting: policy-aware recommendations, preservation, funding gap, plans, partial/no-feasible states, data limits and integrity checks passed.');
