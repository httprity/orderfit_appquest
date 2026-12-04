import type { DealView, EvaluationResultV1 } from '../api/generated-api';
import type { MobileCreateOrder } from '../api/orderfit';
import { formatMoney } from '../format.ts';
import { dayOfDate, evaluatePlan, type EngineInput } from './order-fitting.ts';

type Costing = NonNullable<MobileCreateOrder['costing']>;
export type MockDeal = DealView & { costing?: Costing | null };

class MockOrderBook {
  drafts = new Map<string, MockDeal>();
  evaluations = new Map<string, EvaluationResultV1>();
  dispatches = new Map<string, string>();
}
const businesses = new Map<string, MockOrderBook>();
export function mockOrderBook(businessId: string) {
  let book = businesses.get(businessId);
  if (!book) {
    book = new MockOrderBook();
    businesses.set(businessId, book);
  }
  return book;
}

export const apparelVariables = {
  fabric: 'Fabric price',
  quantity: 'Order quantity',
  delay: 'Buyer payment delay',
  fx: 'Exchange rate (BDT per foreign unit)',
  wastage: 'Additional fabric wastage',
};
export type ApparelVariable = keyof typeof apparelVariables;
export type Scenario = { variable: ApparelVariable; value: string; decrease: boolean };

function rounded(numerator: bigint, denominator: bigint) {
  return (numerator * 2n + denominator) / (denominator * 2n);
}
function revisedQuote(quote: NonNullable<Costing['cost_fx']>, factor: bigint) {
  const [whole, decimal = ''] = quote.units_per_bdt.split('.');
  return rounded(BigInt(quote.original_minor) * 10n ** BigInt(decimal.length) * factor,
    BigInt(whole + decimal) * 10000n);
}

function adjusted(input: EngineInput, costing: Costing | undefined | null, scenario: Scenario): EngineInput {
  const { variable, value, decrease } = scenario;
  if (variable === 'delay') {
    if (!/^[1-9]\d{0,2}$/.test(value) || input.paymentDay + Number(value) > 365)
      throw new Error('Enter a positive whole delay that keeps payment within 365 days of the order.');
    return { ...input, paymentDay: input.paymentDay + Number(value) };
  }
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(value)) throw new Error('Enter a percentage with up to two decimal places.');
  const [whole, fraction = ''] = value.split('.');
  const bps = BigInt(whole + fraction.padEnd(2, '0')) * (decrease ? -1n : 1n);
  if (!bps || bps <= -10000n || bps > 50000n || (variable === 'wastage' && bps < 0n))
    throw new Error('Use a nonzero change above −100% and up to +500%. Additional wastage must be positive.');
  const factor = 10000n + bps;
  let order = BigInt(input.orderValueMinor);
  const supplier = input.flows.find((flow) => flow.key === 'cost-1' && flow.orderCost);
  let supplierAmount = BigInt(supplier?.amountMinor ?? 0);
  if (variable === 'quantity') {
    if (!costing?.quantity) throw new Error('Record the order quantity to preview a change in pieces.');
    if (BigInt(costing.quantity) * factor % 10000n) throw new Error('Choose a change that results in a whole number of pieces.');
    order = rounded(order * factor, 10000n);
    supplierAmount = rounded(supplierAmount * factor, 10000n);
  } else if (variable === 'fx') {
    if (!costing?.revenue_fx && !costing?.cost_fx) throw new Error('Record a foreign-currency buyer or supplier amount to preview an FX change.');
    if (costing.revenue_fx) order = revisedQuote(costing.revenue_fx, factor);
    if (costing.cost_fx) {
      if (!supplier) throw new Error('The reviewed foreign supplier amount is missing.');
      const localPackaging = supplierAmount - revisedQuote(costing.cost_fx, 10000n);
      if (localPackaging < 0n) throw new Error('The foreign quote exceeds the recorded supplier cost.');
      supplierAmount = localPackaging + revisedQuote(costing.cost_fx, factor);
    }
  } else {
    const fabric = BigInt(costing?.fabric_minor ?? 0);
    if (!supplier || fabric <= 0n || fabric > supplierAmount) throw new Error('Record the fabric portion of supplier cost to preview this change.');
    supplierAmount += rounded(fabric * factor, 10000n) - fabric;
  }
  if (order <= 0n || (supplier && supplierAmount <= 0n)) throw new Error('The change rounds an amount to zero.');
  return {
    ...input,
    orderValueMinor: String(order),
    flows: input.flows.map((flow) => flow === supplier ? { ...flow, amountMinor: String(supplierAmount) } : flow),
  };
}

function forecast(input: EngineInput) {
  // The demo fitter accumulates minor units as JS numbers and allocates one row per day.
  const opening = BigInt(input.openingMinor);
  const orderAndReserve = BigInt(input.orderValueMinor) + BigInt(input.reserveMinor);
  const total = input.flows.reduce(
    (sum, flow) => sum + BigInt(flow.amountMinor),
    orderAndReserve + (opening < 0n ? -opening : opening),
  );
  if (total > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error('These amounts exceed the exact range of the demo forecast.');
  if ([input.coverageThrough, ...input.flows.map(flow => flow.date)].some(date => (dayOfDate(input.startDate, date) ?? Infinity) > 3660))
    throw new Error('The demo forecast supports dates within ten years of the order.');
  const plan = evaluatePlan(input, 0, []);
  if (!plan.ok) throw new Error('The as-is payment schedule cannot be simulated.');
  return plan.result;
}

export function mockApparelPreview(input: EngineInput, costing: Costing | undefined | null, reference: string, scenario: Scenario) {
  const next = adjusted(input, costing, scenario);
  const original = forecast(input);
  const result = forecast(next);
  const money = (n: string) => formatMoney(n, input.currency);
  const delta = scenario.variable === 'delay' ? scenario.value + ' days' : (scenario.decrease ? '−' : '+') + scenario.value + '%';
  const costTotal = (source: EngineInput) => String(source.flows.reduce((sum, f) => f.orderCost ? sum + BigInt(f.amountMinor) : sum, 0n));
  const verdict = (safe: boolean) => safe ? 'Reserve maintained' : 'Below reserve';
  const snapshot = [
    'Demo Apparel What-If · ' + reference,
    apparelVariables[scenario.variable] + ' · ' + delta,
    'Evaluation ' + input.evaluationId + ' · input version ' + input.basis.inputVersion + ' · financial revision ' + input.basis.financialRevision,
    'As-is → What-If',
    'Order value · ' + money(input.orderValueMinor) + ' → ' + money(next.orderValueMinor),
    'Supplier costs · ' + money(costTotal(input)) + ' → ' + money(costTotal(next)),
    'Buyer payment · ' + original.payments[0].date + ' → ' + result.payments[0].date,
    'Lowest cash · ' + money(original.lowest_balance_minor) + ' → ' + money(result.lowest_balance_minor),
    'Funding gap · ' + money(original.funding_gap_minor) + ' → ' + money(result.funding_gap_minor),
    'Affordability · ' + verdict(original.hard_feasible) + ' → ' + verdict(result.hard_feasible),
    'Coverage through ' + result.coverage_through + (result.beyond_coverage ? ' · Projection extends beyond recorded coverage.' : ''),
  ].join('\n');
  return { original, result, snapshot };
}
