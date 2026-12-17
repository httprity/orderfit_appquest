import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';

const calls = [];
const timeoutValues = [];
const globals = {
  Headers,
  AbortController,
  setTimeout(callback, ms) { timeoutValues.push(ms); return setTimeout(callback, ms); },
  clearTimeout,
  fetch: async (url, init) => {
    calls.push({ url, init });
    init.signal.throwIfAborted();
    return { ok: true, text: async () => JSON.stringify({ status: 'completed' }) };
  },
};

async function load(path, dependencies) {
  const source = await readFile(new URL(path, import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } });
  const exports = {};
  runInNewContext(outputText, {
    ...globals,
    exports,
    require(name) {
      assert.ok(name in dependencies, `Unexpected dependency: ${name}`);
      return dependencies[name];
    },
  });
  return exports;
}

const client = await load('../src/lib/api/client.ts', {
  'react-native': { Platform: { OS: 'android' } },
  'expo-crypto': { randomUUID: () => 'request-key' },
  '@/lib/auth/token-store': { getToken: async () => 'synthetic-token', isCurrentToken: () => true },
  '@/lib/config': { config: { apiUrl: 'https://api.example.test', requestTimeoutMs: 15000 } },
});
const ask = await load('../src/lib/api/ask.ts', { '@/lib/api/client': client });
const review = { order_id: 'order-1', confirmed_snapshot: { snapshot_id: 'snapshot-1' }, input_version: 2, financial_revision: 3 };
const pending = { question: 'What if?', need: 'supplier_cost_value', input_hash: 'hash', turn: 1 };
await ask.askConfirmedOrder('business-1', review, { question: '5%', pending, savedInputHash: 'hash', replyLanguage: 'en' });
assert.equal(timeoutValues[0], 210000);
assert.equal(calls[0].url, 'https://api.example.test/api/v1/businesses/business-1/orders/order-1/ask');
assert.equal(calls[0].init.headers.get('Authorization'), 'Bearer synthetic-token');
assert.equal(calls[0].init.headers.get('Idempotency-Key'), 'request-key');
assert.deepEqual(JSON.parse(calls[0].init.body), {
  question: '5%',
  context: { order_id: 'order-1', snapshot_id: 'snapshot-1', input_version: 2, financial_revision: 3, saved_input_hash: 'hash' },
  pending,
  reply_language: 'en',
});
await client.get('/health');
assert.equal(timeoutValues[1], 15000);
const obsolete = new AbortController();
obsolete.abort();
await assert.rejects(client.get('/health', obsolete.signal), { name: 'AbortError' });
assert.equal(timeoutValues[2], 15000);
console.log('Ask request context, timeout and caller cancellation checks passed.');
