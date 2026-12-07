import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';

const source = await readFile(new URL('../src/lib/api/order-command-store.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } });
const deviceSource = await readFile(new URL('../src/lib/device-store.ts', import.meta.url), 'utf8');
const deviceCode = ts.transpileModule(deviceSource, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
const secureValues = new Map();
let nextKey = 0;

function loadStore() {
  const exports = {};
  const validateKey = (key) => assert.match(key, /^[A-Za-z0-9._-]+$/);
  const deviceStore = {};
  runInNewContext(deviceCode, {
    exports: deviceStore,
    require(name) {
      if (name === 'react-native') return { Platform: { OS: 'android' } };
      assert.equal(name, 'expo-secure-store');
      return {
        async getItemAsync(key) { validateKey(key); return secureValues.get(key) ?? null; },
        async setItemAsync(key, value) { validateKey(key); secureValues.set(key, value); },
        async deleteItemAsync(key) { validateKey(key); secureValues.delete(key); },
      };
    },
  });
  const modules = {
    '@/lib/device-store': deviceStore,
    '@/lib/api/client': { newIdempotencyKey: () => `key-${++nextKey}` },
  };
  runInNewContext(outputText, {
    exports,
    require: (name) => modules[name],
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
const native = loadStore();
const saved = await native.prepareOrderCommand(input);
const restarted = loadStore();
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

assert.equal(secureValues.size, 0);

console.log('check-order-command-store: ok');
