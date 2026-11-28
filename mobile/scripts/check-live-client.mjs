import assert from 'node:assert/strict';

import { hostedApiUrl, resolveApiUrl, resolveDataMode } from '../src/lib/config.ts';
import {
  clearWebSessionToken,
  readWebSessionToken,
  writeWebSessionToken,
} from '../src/lib/auth/web-session.ts';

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
const storage = {
  getItem: (key) => (saved.has(key) ? saved.get(key) : null),
  setItem: (key, value) => saved.set(key, value),
  removeItem: (key) => saved.delete(key),
};
assert.equal(readWebSessionToken(storage), null);
writeWebSessionToken(storage, '');
assert.equal(readWebSessionToken(storage), null);
writeWebSessionToken(storage, 'session-token');
assert.equal(readWebSessionToken(storage), 'session-token');
clearWebSessionToken(storage);
assert.equal(readWebSessionToken(storage), null);
assert.equal(readWebSessionToken(null), null);

console.log('Live client config and web session storage checks passed.');
