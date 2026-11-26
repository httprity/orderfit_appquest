import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { ApiError, onSessionExpired } from '@/lib/api/client';
import { orderfitApi, type MobileSessionView, type MobileSignUp } from '@/lib/api/orderfit';
import { clearToken, getToken, setToken } from '@/lib/auth/token-store';
import { config } from '@/lib/config';
import { startMockCashSettings } from '@/lib/mock/cash-settings';
import { mockMembers, mockSession } from '@/lib/mock/data';

/**
 * Session state for routing. Sign-in is the existing OrderFit email + password session.
 * Applink OTP is NOT used to sign in: it only links a phone number to a subscription.
 */
type SessionState =
  | { status: 'loading' }
  | { status: 'signed-out' }
  | { status: 'signed-in'; email: string; businessId: string; role: MobileSessionView['memberships'][number]['role'] };

type SessionContextValue = {
  state: SessionState;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (body: MobileSignUp) => Promise<void>;
  signOut: () => Promise<void>;
};

const demoAccounts = new Set<string>();

function activeBusiness(session: MobileSessionView): SessionState {
  const membership = session.memberships[0];
  if (!membership) throw new ApiError('No business membership', 'NO_BUSINESS_MEMBERSHIP', 403);
  if (session.memberships.length !== 1) {
    throw new ApiError('Select a business before continuing', 'BUSINESS_SELECTION_REQUIRED', 403);
  }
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

  const clearSession = useCallback(async () => {
    try {
      if (config.dataMode === 'live') await clearToken();
    } finally {
      setState({ status: 'signed-out' });
    }
  }, []);

  const signOut = useCallback(async () => {
    if (config.dataMode === 'live') await orderfitApi.signOut();
    await clearSession();
  }, [clearSession]);

  useEffect(() => onSessionExpired(() => void clearSession()), [clearSession]);

  const signIn = useCallback(async (email: string, password: string) => {
    if (config.dataMode === 'mock') {
      const demoEmail = email.toLowerCase();
      if (demoAccounts.has(demoEmail)) {
        setState({ status: 'signed-in', email, businessId: `demo:${demoEmail}`, role: 'owner' });
        return;
      }
      const member = mockMembers.find((entry) => entry.email === email.toLowerCase());
      setState({ status: 'signed-in', email, businessId: mockSession.businessId, role: member?.role ?? 'viewer' });
      return;
    }
    const result = await orderfitApi.signIn({ email, password });
    const session = activeBusiness(result.session);
    await setToken(result.token);
    setState(session);
  }, []);

  const signUp = useCallback(async (body: MobileSignUp) => {
    if (config.dataMode === 'mock') {
      const email = body.email.toLowerCase();
      if (demoAccounts.has(email) || mockMembers.some((entry) => entry.email === email)) throw new ApiError('Email in use', 'EMAIL_IN_USE', 409);
      demoAccounts.add(email);
      startMockCashSettings(`demo:${email}`, body.cash_settings);
      return;
    }
    await orderfitApi.signUp(body);
  }, []);
  const value = useMemo(() => ({ state, signIn, signUp, signOut }), [state, signIn, signUp, signOut]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession must be used inside SessionProvider');
  return value;
}
