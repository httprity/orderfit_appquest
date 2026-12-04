import assert from 'node:assert/strict';
import { mockApparelPreview, mockOrderBook } from '../src/lib/mock/apparel-what-if.ts';

const input = {
  dealId: 'demo-17', evaluationId: 'ev-17', currency: 'BDT',
  basis: { dealVersion: 2, inputVersion: 1, financialRevision: 3 },
  startDate: '2026-12-01', coverageThrough: '2026-12-20',
  openingMinor: '4100', reserveMinor: '1000', orderValueMinor: '10000', paymentDay: 3,
  fitting: { supplierTerms: [], production: [], workMilestones: [] }, comparison: [],
  flows: [
    { key: 'cost-1', date: '2026-12-02', direction: 'out', amountMinor: '3000', kind: 'supplier_payment', orderCost: true },
    { key: 'rent', date: '2026-12-05', direction: 'out', amountMinor: '1500', kind: 'rent', orderCost: false },
  ],
};
const quote = (original_minor) => ({ currency: 'USD', original_minor, units_per_bdt: '0.03', updated_at: '2026-12-01T00:00:00Z' });
// Supplier quote covers 2500 foreign-denominated BDT minor, plus 500 local packaging.
const costing = { quantity: 20, fabric_minor: '1800', revenue_fx: quote('300'), cost_fx: quote('75') };
const original = JSON.stringify({ input, costing });
const run = (variable, value, decrease = false, evidence = costing) =>
  mockApparelPreview(input, evidence, 'ORDER-17', { variable, value, decrease });
const cost = ({ result }) => result.flows.find((f) => f.key === 'cost-1').amountMinor;
const fabric = run('fabric', '10');
assert.equal(cost(fabric), '3180');
assert.equal(fabric.original.hard_feasible, true);
assert.equal(fabric.result.hard_feasible, false);
assert.equal(fabric.result.funding_gap_minor, '80');
assert.equal(cost(run('wastage', '3')), '3054');
const quantity = run('quantity', '10', true);
assert.equal(cost(quantity), '2700');
assert.equal(quantity.result.payments[0].amountMinor, '9000');
const fx = run('fx', '10');
assert.equal(cost(fx), '3250');
assert.equal(fx.result.payments[0].amountMinor, '11000');
assert.equal(fx.result.flows.find((flow) => flow.key === 'rent').amountMinor, '1500');
const delay = run('delay', '3');
assert.equal(delay.result.payments[0].date, '2026-12-07');
assert.equal(delay.result.funding_gap_minor, '1400');
const submitted = { variable: 'fabric', value: '10', decrease: false };
const frozen = mockApparelPreview(input, costing, 'ORDER-17', submitted).snapshot;
submitted.value = '80';
assert.match(frozen, /Fabric price · \+10%/);
assert.match(frozen, /Affordability · Reserve maintained → Below reserve/);
assert.equal(JSON.stringify({ input, costing }), original);
for (const [variable, message] of [['fabric', /fabric portion/], ['wastage', /fabric portion/], ['fx', /foreign-currency/], ['quantity', /order quantity/]])
  assert.throws(() => run(variable, '5', false, null), message);
assert.throws(() => run('quantity', '1'), /whole number/);
assert.throws(() => run('delay', '365'), /365 days/);
assert.throws(() => run('wastage', '5', true), /positive/);
assert.throws(() => run('fabric', '1.001'), /decimal/);
const businessA = mockOrderBook('A');
businessA.drafts.set(input.dealId, { costing });
assert.deepEqual(mockOrderBook('A').drafts.get(input.dealId).costing, costing);
assert.equal(mockOrderBook('B').drafts.has(input.dealId), false);
console.log('Mock apparel scenarios, evidence isolation and consultation snapshots passed.');

// Exercise the order API hook entry points with a mock session and immediate React Query callbacks.
const { readFile } = await import('node:fs/promises');
const { runInNewContext } = await import('node:vm');
const { default: ts } = await import('typescript');
const hooksSource = await readFile(new URL('../src/lib/api/hooks.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(hooksSource, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } });
let businessId = 'hook-a';
const modules = {
  '@tanstack/react-query': { useMutation: options => options, useQuery: options => options, useQueryClient: () => ({}) },
  '@/lib/api/client': { newIdempotencyKey: () => 'new-id', ApiError: Error },
  '@/lib/auth/session': { useSession: () => ({ state: { status: 'signed-in', businessId, role: 'owner' } }) },
  '@/lib/config': { config: { dataMode: 'mock' } },
  '@/lib/mock/apparel-what-if': await import('../src/lib/mock/apparel-what-if.ts'),
  '@/lib/mock/order-fitting': await import('../src/lib/mock/order-fitting.ts'),
  '@/lib/mock/data': await import('../src/lib/mock/data.ts'),
};
const hooks = {};
runInNewContext(outputText, { exports: hooks, require: id => modules[id] ?? {}, setTimeout: callback => callback() });
const body = { public_ref: 'MY-ORDER', order_date: input.startDate, delivery_date: input.startDate, payment_days: 3,
  customer_id: 'cu-1', order_value_minor: '10000', supplier_cost: { event_date: '2026-12-02', amount_minor: '3000' }, costing: { ...costing } };
const id = await hooks.useCreateOrder().mutationFn({ body, mockCash: { reserveMinor: '1000', openingMinor: '4100' } });
body.costing.fabric_minor = '1';
const draft = await hooks.useDeal(id).queryFn();
assert.equal(draft.costing.fabric_minor, '1800');
const review = await hooks.useOrderReview(draft).queryFn();
await hooks.useConfirmEvaluation(draft).mutationFn({ review });
const confirmed = await hooks.useDeal(id).queryFn();
const evaluation = await hooks.useEvaluation(confirmed.live_evaluation_id, id).queryFn();
const preview = await hooks.useMockApparelPreview(confirmed, evaluation).mutationFn({ variable: 'fabric', value: '10', decrease: false });
assert.equal(cost(preview), '3180');
assert.match(preview.snapshot, /MY-ORDER/);
businessId = 'hook-b';
assert.ok(!(await hooks.useDeals().queryFn()).items.some(deal => deal.id === id));
await assert.rejects(hooks.useDeal(id).queryFn(), /Order not found/);
await assert.rejects(
  hooks.useMockApparelPreview(confirmed, evaluation).mutationFn({ variable: 'delay', value: '1', decrease: false }),
  /active business/,
);
console.log('Create, confirm, evaluate, scenario preview and business switch passed.');
