import type { MobileSession, MobileSessionView } from './session-types';

export type Membership = MobileSessionView['memberships'][number];
export type MembershipRole = Membership['role'];

export type SessionState =
  | { status: 'loading' }
  | { status: 'signed-out' }
  | { status: 'select-business'; userId: string; email: string; memberships: readonly Membership[] }
  | {
      status: 'signed-in';
      userId: string;
      email: string;
      businessId: string;
      role: MembershipRole;
      memberships: readonly Membership[];
    };

export type SignOutOutcome = {
  localCleared: true;
  serverRevoked: boolean;
};

export class SessionAuthError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(message: string, code: string, status: number) {
    super(message);
    this.name = 'SessionAuthError';
    this.code = code;
    this.status = status;
  }
}

export function resolveSessionFromMemberships(session: MobileSessionView): SessionState {
  if (session.memberships.length === 0) {
    throw new SessionAuthError('No business membership', 'NO_BUSINESS_MEMBERSHIP', 403);
  }
  if (session.memberships.length === 1) {
    const sole = session.memberships[0];
    return {
      status: 'signed-in',
      userId: session.user_id,
      email: session.email,
      businessId: sole.business_id,
      role: sole.role,
      memberships: session.memberships,
    };
  }
  return {
    status: 'select-business',
    userId: session.user_id,
    email: session.email,
    memberships: session.memberships,
  };
}

export function selectAuthorizedMembership(state: SessionState, businessId: string): SessionState {
  if (state.status !== 'select-business' && state.status !== 'signed-in') {
    throw new SessionAuthError('Sign in before selecting a business', 'SESSION_INVALID', 401);
  }
  const found = state.memberships.find((m) => m.business_id === businessId);
  if (!found) {
    throw new SessionAuthError('Select a business before continuing', 'BUSINESS_SELECTION_REQUIRED', 403);
  }
  return {
    status: 'signed-in',
    userId: state.userId,
    email: state.email,
    businessId: found.business_id,
    role: found.role,
    memberships: state.memberships,
  };
}

export function switchAuthorizedBusiness(state: SessionState): SessionState {
  if (state.status !== 'signed-in' || state.memberships.length <= 1) {
    return state;
  }
  return {
    status: 'select-business',
    userId: state.userId,
    email: state.email,
    memberships: state.memberships,
  };
}

export type SessionLifecycleDeps = {
  getToken: () => Promise<string | null>;
  setToken: (token: string) => Promise<void>;
  clearToken: () => Promise<void>;
  fetchMe: () => Promise<MobileSessionView>;
  signInRequest: (email: string, password: string) => Promise<MobileSession | { session: MobileSession['session']; csrf_token: string }>;
  revokeServer: (token?: string) => Promise<void>;
  onStateChange: (next: SessionState) => void;
  onClearCaches: () => void;
};

export function createSessionLifecycle(deps: SessionLifecycleDeps) {
  let epoch = 0;
  let credentialWork: Promise<unknown> = Promise.resolve();

  function queueCredentialWork<T>(work: () => Promise<T>): Promise<T> {
    const result = credentialWork.then(work);
    credentialWork = result.catch(() => {});
    return result;
  }

  async function clearSession(): Promise<void> {
    epoch += 1;
    deps.onClearCaches();
    deps.onStateChange({ status: 'signed-out' });
    await queueCredentialWork(deps.clearToken);
  }

  async function signOut(): Promise<SignOutOutcome> {
    epoch += 1;
    deps.onClearCaches();
    deps.onStateChange({ status: 'signed-out' });
    const token = await queueCredentialWork(async () => {
      try {
        return await deps.getToken();
      } finally {
        await deps.clearToken();
      }
    });
    if (!token) {
      return { localCleared: true, serverRevoked: true };
    }
    try {
      await deps.revokeServer(token);
      return { localCleared: true, serverRevoked: true };
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      if (status === 401) {
        return { localCleared: true, serverRevoked: true };
      }
      return { localCleared: true, serverRevoked: false };
    }
  }

  async function bootstrap(): Promise<void> {
    const startEpoch = epoch;
    const token = await queueCredentialWork(deps.getToken);
    if (startEpoch !== epoch) return;
    if (!token) {
      deps.onStateChange({ status: 'signed-out' });
      return;
    }
    try {
      const me = await deps.fetchMe();
      if (startEpoch !== epoch) return;
      deps.onStateChange(resolveSessionFromMemberships(me));
    } catch {
      if (startEpoch !== epoch) return;
      await queueCredentialWork(async () => {
        if (startEpoch === epoch) await deps.clearToken();
      });
      if (startEpoch !== epoch) return;
      deps.onClearCaches();
      deps.onStateChange({ status: 'signed-out' });
    }
  }

  async function signIn(email: string, password: string): Promise<void> {
    const startEpoch = ++epoch;
    const result = await deps.signInRequest(email, password);
    if (startEpoch !== epoch) return;
    const nextState = resolveSessionFromMemberships(result.session);
    await queueCredentialWork(async () => {
      if (startEpoch !== epoch) return;
      if ('token' in result) await deps.setToken(result.token);
      if (startEpoch === epoch) deps.onStateChange(nextState);
    });
  }

  return {
    clearSession,
    signOut,
    bootstrap,
    signIn,
    currentEpoch: () => epoch,
  };
}
