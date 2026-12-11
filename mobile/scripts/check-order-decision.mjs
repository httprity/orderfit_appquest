import assert from 'node:assert/strict';
import { approvalChecks, chatScope, currentFit, decisionVerdict, fitKey } from '../src/lib/order-decision.ts';

for (const [verdict, expected] of [
  ['safe', 'safe'], ['accept_as_is', 'safe'], ['adjust', 'adjust'], ['accept_with_changes', 'adjust'],
  ['unsafe', 'risk'], ['not_safe', 'risk'], ['decline_or_renegotiate', 'risk'],
  ['review', null], ['needs_input', null], [undefined, null],
]) {
  assert.equal(decisionVerdict(verdict), expected);
}

const terms = { bps: 3400, advanceDate: '2026-12-10', remainingDate: '2026-12-28' };
const first = fitKey('order:inputs-1', terms);
const current = fitKey('order:inputs-1', { ...terms, bps: 4000 });
let newest;
await Promise.all([
  Promise.resolve({ key: current, value: 'current' }).then((response) => { newest = currentFit(current, response); }),
  new Promise(resolve => setTimeout(resolve, 20, { key: first, value: 'superseded' })).then((response) => {
    assert.equal(currentFit(current, response), undefined);
  }),
]);
assert.equal(newest, 'current');
assert.notEqual(fitKey('order:inputs-2', terms), first);
assert.notEqual(fitKey('order:inputs-1', { ...terms, remainingDate: '2026-12-29' }), first);
assert.equal(currentFit(null, { key: first, value: 'stale' }), undefined);

for (const cash of [false, true]) {
  for (const policy of [false, true]) {
    for (const permission of [false, true]) {
      assert.deepEqual(approvalChecks(cash, policy, permission), { cash, policy, permission, allowed: cash && policy && permission });
    }
  }
}

const scope = chatScope('business-a', 'order-a', 'snapshot-1');
const chats = new Map([[scope, ['A question about order A']]]);
assert.deepEqual(chats.get(chatScope('business-a', 'order-a', 'snapshot-1')), ['A question about order A']);
assert.equal(chats.get(chatScope('business-a', 'order-b', 'snapshot-1')), undefined);
assert.equal(chats.get(chatScope('business-b', 'order-a', 'snapshot-1')), undefined);
assert.equal(chats.get(chatScope('business-a', 'order-a', 'snapshot-2')), undefined);
console.log('Decision route verdicts, stale Fit results, independent approval checks and chat scope passed.');
