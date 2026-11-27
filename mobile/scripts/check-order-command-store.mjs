import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';

const source = await readFile(new URL('../src/lib/api/order-command-store.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } });
const secureValues = new Map();
let nextKey = 0;

function loadStore(platform, storage = new Proxy({}, { get() { assert.fail('Order payloads must stay out of localStorage'); } })) {
  const exports = {};
  const validateKey = (key) => assert.match(key, /^[A-Za-z0-9._-]+$/);
  const modules = {
    'expo-secure-store': {
      async getItemAsync(key) { validateKey(key); return secureValues.get(key) ?? null; },
      async setItemAsync(key, value) { validateKey(key); secureValues.set(key, value); },
      async deleteItemAsync(key) { validateKey(key); secureValues.delete(key); },
    },
    'react-native': { Platform: { OS: platform } },
    '@/lib/api/client': { newIdempotencyKey: () => `key-${++nextKey}` },
  };
  runInNewContext(outputText, {
    exports,
    require: (name) => modules[name],
    localStorage: storage,
  });
  return exports;
}

const input = {
  userScope: 'account@example.test',
  businessId: 'business',
  orderId: 'order',
  operation: 'update_order',
  expectedVersion: 7,
  body: { expected_version: 7, public_ref: 'order-ref' },
};
const scope = [input.userScope, input.businessId, input.orderId, input.operation];
const native = loadStore('android');
const saved = await native.prepareOrderCommand(input);
const restarted = loadStore('android');
const recovered = await restarted.getPendingOrderCommand(...scope);
assert.equal(recovered.key, saved.key);
assert.equal(JSON.stringify(recovered.body), JSON.stringify(input.body));
assert.equal((await restarted.prepareOrderCommand(input)).key, saved.key);
assert.equal(await restarted.getPendingOrderCommand('account_example.test', ...scope.slice(1)), null);
assert.equal(await restarted.getPendingOrderCommand(input.userScope, 'other-business', ...scope.slice(2)), null);
await restarted.clearOrderCommand(...scope, 'other-key');
assert.equal((await restarted.getPendingOrderCommand(...scope)).key, saved.key);
await restarted.clearOrderCommand(...scope, saved.key);
assert.equal(await restarted.getPendingOrderCommand(...scope), null);

const web = loadStore('web');
const webSaved = await web.prepareOrderCommand(input);
assert.equal((await web.getPendingOrderCommand(...scope)).key, webSaved.key);
web.clearBrowserOrderCommands();
assert.equal(await web.getPendingOrderCommand(...scope), null);
assert.equal(await loadStore('web').getPendingOrderCommand(...scope), null);
assert.equal(secureValues.size, 0);

const legacyValues = new Map([
  ['orderfit.cmd.account@example.test.business.order.update_order', '{"userScope":"account@example.test"}'],
  ['orderfit.cmd.account@example.test.other.business.order.update_order', '{"userScope":"account@example.test.other"}'],
  ['unrelated', '{"userScope":"account@example.test"}'],
]);
const legacyWeb = loadStore('web', {
  get length() { return legacyValues.size; },
  key: (index) => [...legacyValues.keys()][index],
  getItem: (key) => legacyValues.get(key),
  removeItem: (key) => legacyValues.delete(key),
});
legacyWeb.removeLegacyBrowserOrderCommands(input.userScope);
assert.deepEqual([...legacyValues.keys()], ['orderfit.cmd.account@example.test.other.business.order.update_order', 'unrelated']);

console.log('check-order-command-store: ok');
