import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { onSessionExpired } from '@/lib/api/client';
import { orderfitApi } from '@/lib/api/orderfit';
import { clearToken, getToken, setToken } from '@/lib/auth/token-store';
import { config } from '@/lib/config';
import { mockSession } from '@/lib/mock/data';

/**
 * Session state for routing. Sign-in is the existing OrderFit email + password session.
 * Applink OTP is NOT used to sign in: it only links a phone number to a subscription.
 */
type SessionState =
  | { status: 'loading' }
  | { status: 'signed-out' }
  | { status: 'signed-in'; email: string; businessId: string | null };

type SessionContextValue = {
  state: SessionState;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
};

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
        if (active) setState({ status: 'signed-in', email: me.email, businessId: me.memberships[0]?.business_id ?? null });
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
    await clearToken();
    setState({ status: 'signed-out' });
  }, []);

  useEffect(() => onSessionExpired(() => void signOut()), [signOut]);

  const signIn = useCallback(async (email: string, password: string) => {
    if (config.dataMode === 'mock') {
      setState({ status: 'signed-in', email: email || mockSession.email, businessId: mockSession.businessId });
      return;
    }
    const result = await orderfitApi.signIn({ email, password });
    await setToken(result.token);
    setState({ status: 'signed-in', email: result.session.email, businessId: result.session.memberships[0]?.business_id ?? null });
  }, []);

  const value = useMemo(() => ({ state, signIn, signOut }), [state, signIn, signOut]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession must be used inside SessionProvider');
  return value;
}
