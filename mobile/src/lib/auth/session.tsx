import {mockSectorProfiles} from '@/lib/sectors';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';

import { ApiError, onSessionExpired } from '@/lib/api/client';
import { clearBrowserOrderCommands, removeLegacyBrowserOrderCommands } from '@/lib/api/order-command-store';
import { orderfitApi, type MobileSignUp } from '@/lib/api/orderfit';
import {
  createSessionLifecycle,
  selectAuthorizedMembership,
  switchAuthorizedBusiness,
  type SessionState,
  type SignOutOutcome,
} from '@/lib/auth/session-state';
import { clearToken, getToken, setToken } from '@/lib/auth/token-store';
import { config } from '@/lib/config';
import { startMockCashSettings } from '@/lib/mock/cash-settings';
import { mockMembers, mockSession } from '@/lib/mock/data';

export type { SessionState, SignOutOutcome };

/**
 * Session state for routing. Sign-in is the existing OrderFit email + password session.
 * Applink OTP is NOT used to sign in: it only links a phone number to a subscription.
 */
type SessionContextValue = {
  state: SessionState;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (body: MobileSignUp) => Promise<void>;
  signOut: () => Promise<SignOutOutcome>;
  selectBusiness: (businessId: string) => void;
  switchBusiness: () => void;
};

const demoAccounts = new Set<string>();
const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<SessionState>(() =>
    config.dataMode === 'mock' ? { status: 'signed-out' } : { status: 'loading' },
  );
  const mockEpochRef = useRef(0);

  const [lifecycle] = useState(() =>
    createSessionLifecycle({
      getToken,
      setToken,
      clearToken,
      fetchMe: () => orderfitApi.me(),
      signInRequest: (email, password) => orderfitApi.signIn({ email, password }),
      revokeServer: (token) => orderfitApi.signOut(token),
      onStateChange: setState,
      onClearCaches: () => {
        clearBrowserOrderCommands();
        // React Query cache is cleared in RootLayout whenever active businessId changes or signs out.
      },
    }),
  );

  useEffect(() => {
    if (config.dataMode !== 'mock') {
      void lifecycle.bootstrap();
    }
  }, [lifecycle]);

  const accountEmail = state.status === 'signed-in' || state.status === 'select-business' ? state.email : null;
  useEffect(() => {
    if (accountEmail) removeLegacyBrowserOrderCommands(accountEmail);
  }, [accountEmail]);

  const signOut = useCallback(async (): Promise<SignOutOutcome> => {
    if (config.dataMode === 'mock') {
      mockEpochRef.current += 1;
      clearBrowserOrderCommands();
      setState({ status: 'signed-out' });
      return { localCleared: true, serverRevoked: true };
    }
    return await lifecycle.signOut();
  }, [lifecycle]);

  useEffect(() => {
    return onSessionExpired(() => {
      if (config.dataMode === 'mock') {
        mockEpochRef.current += 1;
        clearBrowserOrderCommands();
        setState({ status: 'signed-out' });
        return;
      }
      void lifecycle.clearSession();
    });
  }, [lifecycle]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      if (config.dataMode === 'mock') {
        const demoEmail = email.toLowerCase();
        if (demoAccounts.has(demoEmail)) {
          const businessId = `demo:${demoEmail}`;
          setState({
            status: 'signed-in',
            userId: demoEmail,
            email,
            businessId,
            role: 'owner',
            memberships: [{ business_id: businessId, role: 'owner' }],
          });
          return;
        }
        const member = mockMembers.find((entry) => entry.email === demoEmail);
        const role = member?.role ?? 'viewer';
        setState({
          status: 'signed-in',
          userId: demoEmail,
          email,
          businessId: mockSession.businessId,
          role,
          memberships: [{ business_id: mockSession.businessId, role }],
        });
        return;
      }
      await lifecycle.signIn(email, password);
    },
    [lifecycle],
  );

  const signUp = useCallback(async (body: MobileSignUp) => {
    if (config.dataMode === 'mock') {
      const email = body.email.toLowerCase();
      if (demoAccounts.has(email) || mockMembers.some((entry) => entry.email === email)) {
        throw new ApiError('Email in use', 'EMAIL_IN_USE', 409);
      }
      demoAccounts.add(email);
      mockSectorProfiles.set(`demo:${email}`,body.sector);
      startMockCashSettings(`demo:${email}`, body.cash_settings);
      return;
    }
    await orderfitApi.signUp(body);
  }, []);

  const selectBusiness = useCallback((businessId: string) => {
    setState((current) => selectAuthorizedMembership(current, businessId));
  }, []);

  const switchBusiness = useCallback(() => {
    setState((current) => switchAuthorizedBusiness(current));
  }, []);

  const value = useMemo(
    () => ({ state, signIn, signUp, signOut, selectBusiness, switchBusiness }),
    [state, signIn, signUp, signOut, selectBusiness, switchBusiness],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext);
  if (!value) throw new Error('useSession must be used inside SessionProvider');
  return value;
}
