import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';

import {
  hostedApiUrl,
  resolveApiUrl,
  resolveBrowserApiUrl,
  resolveDataMode,
} from '../src/lib/config.ts';

assert.equal(resolveDataMode(undefined, 'development'), 'mock');
assert.equal(resolveDataMode(undefined, 'test'), 'mock');
assert.equal(resolveDataMode('mock', 'production'), 'live');
assert.equal(resolveDataMode('mock', 'production', '0'), 'live');
assert.equal(resolveDataMode('mock', 'production', '1'), 'mock');
assert.equal(resolveDataMode('mock', 'development'), 'mock');
assert.equal(resolveDataMode(undefined, 'production'), 'live');
assert.equal(resolveDataMode('live', 'development'), 'live');

assert.equal(resolveApiUrl(undefined, 'mock'), 'http://127.0.0.1:8001');
assert.equal(resolveApiUrl(undefined, 'live'), hostedApiUrl);
assert.equal(resolveApiUrl('https://54.206.191.253.sslip.io/', 'live'), hostedApiUrl);
assert.equal(resolveApiUrl('http://10.0.2.2:8001', 'live'), 'http://10.0.2.2:8001');
assert.equal(resolveBrowserApiUrl(undefined, 'live'), '');
assert.equal(resolveBrowserApiUrl('https://api.example.test/', 'live'), 'https://api.example.test');
const vercelConfig = JSON.parse(await readFile(new URL('../vercel.json', import.meta.url), 'utf8'));
assert.deepEqual(vercelConfig.rewrites[0], {
  source: '/api/:path*',
  destination: `${hostedApiUrl}/api/:path*`,
});
const csp = vercelConfig.headers[0].headers.find((header) => header.key === 'Content-Security-Policy')?.value;
assert.match(csp, /connect-src 'self'/);
assert.doesNotMatch(csp, /connect-src[^;]*sslip\.io/);

const saved = new Map();
const secureStore = {
  async getItemAsync(key) { return saved.get(key) ?? null; },
  async setItemAsync(key, value) { saved.set(key, value); },
  async deleteItemAsync(key) { saved.delete(key); },
};
const source = await readFile(new URL('../src/lib/auth/token-store.ts', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } });
const deviceSource = await readFile(new URL('../src/lib/device-store.ts', import.meta.url), 'utf8');
const deviceCode = ts.transpileModule(deviceSource, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
function loadTokens() {
  const deviceStore = {};
  runInNewContext(deviceCode, {
    exports: deviceStore,
    require(name) {
      if (name === 'react-native') return { Platform: { OS: 'android' } };
      assert.equal(name, 'expo-secure-store');
      return secureStore;
    },
  });
  const exports = {};
  runInNewContext(outputText, {
    exports,
    require(name) {
      if (name === 'react-native') return { Platform: { OS: 'android' } };
      assert.equal(name, '@/lib/device-store');
      return deviceStore;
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

const browserExports = {};
let removedLegacyKey = '';
runInNewContext(outputText, {
  exports: browserExports,
  localStorage: { removeItem(key) { removedLegacyKey = key; } },
  require(name) {
    if (name === 'react-native') return { Platform: { OS: 'web' } };
    assert.equal(name, '@/lib/device-store');
    return {};
  },
});
assert.equal(removedLegacyKey, 'orderfit.session');
assert.equal(await browserExports.getToken(), 'cookie-session');
assert.equal(browserExports.isCurrentToken('cookie-session'), true);
await browserExports.setToken('must-not-persist');
assert.equal(await browserExports.getToken(), 'cookie-session');

console.log('Live client config and native session storage checks passed.');
