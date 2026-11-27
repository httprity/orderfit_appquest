import assert from 'node:assert/strict';

import {
  createSessionLifecycle,
  resolveSessionFromMemberships,
  selectAuthorizedMembership,
  switchAuthorizedBusiness,
} from '../src/lib/auth/session-state.ts';

// 1. Sole membership opens automatically; 0 throws; multiple requires selection.
assert.throws(
  () => resolveSessionFromMemberships({ user_id: 'u1', email: 'a@example.com', memberships: [] }),
  (err) => err?.code === 'NO_BUSINESS_MEMBERSHIP',
);

const sole = resolveSessionFromMemberships({
  user_id: 'u1',
  email: 'a@example.com',
  memberships: [{ business_id: 'b1', role: 'owner' }],
});
assert.equal(sole.status, 'signed-in');
assert.equal(sole.userId, 'u1');
assert.equal(sole.businessId, 'b1');
assert.equal(sole.role, 'owner');

const multi = resolveSessionFromMemberships({
  user_id: 'u1',
  email: 'a@example.com',
  memberships: [
    { business_id: 'b1', role: 'owner' },
    { business_id: 'b2', role: 'risk_officer' },
  ],
});
assert.equal(multi.status, 'select-business');
assert.equal(multi.memberships.length, 2);

// 2. Authorized selection vs unauthorized selection.
assert.throws(
  () => selectAuthorizedMembership(multi, 'b-not-mine'),
  (err) => err?.code === 'BUSINESS_SELECTION_REQUIRED',
);

const selected = selectAuthorizedMembership(multi, 'b2');
assert.equal(selected.status, 'signed-in');
assert.equal(selected.userId, 'u1');
assert.equal(selected.businessId, 'b2');
assert.equal(selected.role, 'risk_officer');

// 3. Switching returns to select-business when multiple memberships exist.
const switched = switchAuthorizedBusiness(selected);
assert.equal(switched.status, 'select-business');
assert.equal(switched.userId, 'u1');
assert.equal(switched.memberships.length, 2);

// 4. Offline sign-out clears local access immediately before server revocation settles.
{
  let storedToken = 'tok-123';
  const events = [];
  let currentState = { status: 'loading' };
  let rejectRevoke;

  const controller = createSessionLifecycle({
    getToken: async () => storedToken,
    setToken: async (t) => {
      storedToken = t;
      events.push(`setToken:${t}`);
    },
    clearToken: async () => {
      storedToken = null;
      events.push('clearToken');
    },
    fetchMe: async () => ({
      user_id: 'u1',
      email: 'a@example.com',
      memberships: [{ business_id: 'b1', role: 'owner' }],
    }),
    signInRequest: async () => ({
      token: 'tok-new',
      session: {
        user_id: 'u1',
        email: 'a@example.com',
        memberships: [{ business_id: 'b1', role: 'owner' }],
      },
    }),
    revokeServer: async (token) => {
      events.push(`revokeStart:${token}`);
      return await new Promise((_resolve, reject) => {
        rejectRevoke = reject;
      });
    },
    onStateChange: (next) => {
      currentState = next;
      events.push(`state:${next.status}`);
    },
    onClearCaches: () => {
      events.push('clearCaches');
    },
  });

  const signOutPromise = controller.signOut();
  // Let the serialized local storage work finish before the network settles.
  await new Promise(setImmediate);

  assert.equal(storedToken, null, 'token must be cleared immediately even while offline/pending');
  assert.equal(currentState.status, 'signed-out', 'state must become signed-out immediately');
  assert.ok(events.includes('clearCaches'), 'caches must be cleared immediately');
  assert.ok(events.includes('revokeStart:tok-123'), 'captured token must be sent to server revocation');

  rejectRevoke(new Error('Network offline'));
  const outcome = await signOutPromise;
  assert.deepEqual(outcome, { localCleared: true, serverRevoked: false });
  assert.equal(currentState.status, 'signed-out');
}

// 5. Late bootstrap / signIn responses cannot restore a signed-out session.
{
  let storedToken = 'tok-boot';
  let currentState = { status: 'loading' };
  let resolveMe;
  let resolveSignIn;

  const controller = createSessionLifecycle({
    getToken: async () => storedToken,
    setToken: async (t) => {
      storedToken = t;
    },
    clearToken: async () => {
      storedToken = null;
    },
    fetchMe: async () =>
      await new Promise((resolve) => {
        resolveMe = resolve;
      }),
    signInRequest: async () =>
      await new Promise((resolve) => {
        resolveSignIn = resolve;
      }),
    revokeServer: async () => {},
    onStateChange: (next) => {
      currentState = next;
    },
    onClearCaches: () => {},
  });

  const bootPromise = controller.bootstrap();
  await new Promise(setImmediate);
  await controller.signOut();
  assert.equal(currentState.status, 'signed-out');

  resolveMe({
    user_id: 'u1',
    email: 'a@example.com',
    memberships: [{ business_id: 'b1', role: 'owner' }],
  });
  await bootPromise;
  assert.equal(currentState.status, 'signed-out', 'late bootstrap response must not restore session');

  const signInPromise = controller.signIn('a@example.com', 'password123456');
  await Promise.resolve();
  await controller.signOut();
  assert.equal(currentState.status, 'signed-out');

  resolveSignIn({
    token: 'tok-late',
    session: {
      user_id: 'u1',
      email: 'a@example.com',
      memberships: [{ business_id: 'b1', role: 'owner' }],
    },
  });
  await signInPromise;
  assert.equal(storedToken, null, 'late signIn response must not persist token');
  assert.equal(currentState.status, 'signed-out', 'late signIn response must not restore session');
}

// 6. Logout clears and revokes a token whose SecureStore write was already running.
{
  let storedToken = null;
  let currentState = { status: 'signed-out' };
  const revoked = [];
  let finishTokenWrite;
  let notifyTokenWrite;
  const tokenWriteStarted = new Promise((resolve) => {
    notifyTokenWrite = resolve;
  });
  const controller = createSessionLifecycle({
    getToken: async () => storedToken,
    setToken: async (token) => {
      notifyTokenWrite();
      await new Promise((resolve) => { finishTokenWrite = resolve; });
      storedToken = token;
    },
    clearToken: async () => { storedToken = null; },
    fetchMe: async () => { throw new Error('Signed-out bootstrap must not fetch'); },
    signInRequest: async () => ({
      token: 'tok-writing',
      session: {
        user_id: 'u1',
        email: 'a@example.com',
        memberships: [{ business_id: 'b1', role: 'owner' }],
      },
    }),
    revokeServer: async (token) => { revoked.push(token); },
    onStateChange: (next) => { currentState = next; },
    onClearCaches: () => {},
  });

  const signInPromise = controller.signIn('a@example.com', 'password123456');
  await tokenWriteStarted;
  const signOutPromise = controller.signOut();
  assert.equal(currentState.status, 'signed-out');
  await new Promise(setImmediate);
  finishTokenWrite();

  await signInPromise;
  assert.deepEqual(await signOutPromise, { localCleared: true, serverRevoked: true });
  assert.equal(storedToken, null);
  assert.deepEqual(revoked, ['tok-writing']);
  await controller.bootstrap();
  assert.equal(currentState.status, 'signed-out');
}

console.log('check-session-lifecycle: ok');
