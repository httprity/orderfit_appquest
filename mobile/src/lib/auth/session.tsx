import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { ApiError, onSessionExpired } from '@/lib/api/client';
import { orderfitApi } from '@/lib/api/orderfit';
import { clearToken, getToken, setToken } from '@/lib/auth/token-store';
import { config } from '@/lib/config';
import type { MembershipView, SessionView, SignUp } from '@/lib/api/generated-api';
import { mockMembers, mockSession } from '@/lib/mock/data';

/**
 * Session state for routing. Sign-in is the existing OrderFit email + password session.
 * Applink OTP is NOT used to sign in: it only links a phone number to a subscription.
 */
type SessionState =
  | { status: 'loading' }
  | { status: 'signed-out' }
  | { status: 'signed-in'; email: string; businessId: string; role: MembershipView['role'] };

type SessionContextValue = {
  state: SessionState;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (body: SignUp) => Promise<void>;
  signOut: () => Promise<void>;
};

const demoAccounts = new Set<string>();

function activeBusiness(session: SessionView): SessionState {
  const membership = session.memberships[0];
  if (!membership) throw new ApiError('No business membership', 'NO_BUSINESS_MEMBERSHIP', 403);
  return { status: 'signed-in', email: session.email, businessId: membership.business_id, role: membership.role };
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>({ status: 'loading' });

  useEffect(() => {
    let active = true;
    (async () => {
      if (config.dataMode === 'mock') {
        if (active) setState({ status: 'signed-out' });
        return;
      }
      const token = await getToken();
      if (!token) return active && setState({ status: 'signed-out' });
      try {
        const me = await orderfitApi.me();
        if (active) setState(activeBusiness(me));
      } catch {
        if (active) setState({ status: 'signed-out' });
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const signOut = useCallback(async () => {
    // TODO(FE): call POST /auth/signout in live mode once BE-01 supports Bearer writes.
    try {
      if (config.dataMode === 'live') await clearToken();
    } finally {
      setState({ status: 'signed-out' });
    }
  }, []);

  useEffect(() => onSessionExpired(() => void signOut()), [signOut]);

  const signIn = useCallback(async (email: string, password: string) => {
    if (config.dataMode === 'mock') {
      const member = mockMembers.find((entry) => entry.email === email.toLowerCase());
      setState({ status: 'signed-in', email, businessId: mockSession.businessId, role: member?.role ?? 'viewer' });
      return;
    }
    const result = await orderfitApi.signIn({ email, password });
    const session = activeBusiness(result.session);
    await setToken(result.token);
    setState(session);
  }, []);

  const signUp = useCallback(async (body: SignUp) => {
    if (config.dataMode !== 'mock') throw new ApiError('Mobile registration is unavailable', 'MOBILE_SIGNUP_UNAVAILABLE', 503);
    const email = body.email.toLowerCase();
    if (demoAccounts.has(email) || mockMembers.some((entry) => entry.email === email)) throw new ApiError('Email in use', 'EMAIL_IN_USE', 409);
    demoAccounts.add(email);
  }, []);
  const value = useMemo(() => ({ state, signIn, signUp, signOut }), [state, signIn, signUp, signOut]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession must be used inside SessionProvider');
  return value;
}
