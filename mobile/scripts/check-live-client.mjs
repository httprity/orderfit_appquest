import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';

import { hostedApiUrl, resolveApiUrl, resolveDataMode } from '../src/lib/config.ts';

assert.equal(resolveDataMode(undefined, 'development'), 'mock');
assert.equal(resolveDataMode(undefined, 'test'), 'mock');
assert.equal(resolveDataMode('mock', 'production'), 'mock');
assert.equal(resolveDataMode(undefined, 'production'), 'live');
assert.equal(resolveDataMode('live', 'development'), 'live');

assert.equal(resolveApiUrl(undefined, 'mock'), 'http://127.0.0.1:8001');
assert.equal(resolveApiUrl(undefined, 'live'), hostedApiUrl);
assert.equal(resolveApiUrl('https://orderfit-api.onrender.com/', 'live'), hostedApiUrl);
assert.equal(resolveApiUrl('http://10.0.2.2:8001', 'live'), 'http://10.0.2.2:8001');

const saved = new Map();
const secureStore = {
  async getItemAsync(key) { return saved.get(key) ?? null; },
  async setItemAsync(key, value) { saved.set(key, value); },
  async deleteItemAsync(key) { saved.delete(key); },
};
const source = await readFile(new URL('../src/lib/auth/token-store.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } });
function loadTokens() {
  const exports = {};
  runInNewContext(outputText, {
    exports,
    require(name) {
      assert.equal(name, 'expo-secure-store');
      return secureStore;
    },
  });
  return exports;
}
const tokens = loadTokens();
assert.equal(await tokens.getToken(), null);
await tokens.setToken('session-token');
assert.equal(tokens.isCurrentToken('session-token'), true);
const restarted = loadTokens();
assert.equal(await restarted.getToken(), 'session-token');
await restarted.clearToken();
assert.equal(restarted.isCurrentToken('session-token'), false);
assert.equal(await loadTokens().getToken(), null);

console.log('Live client config and native session storage checks passed.');
