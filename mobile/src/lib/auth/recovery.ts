import { useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';

import { ApiError, NetworkError, newIdempotencyKey } from '@/lib/api/client';
import type { StringKey } from '@/lib/i18n';

export function useEmailLinkToken() {
  const [token, setToken] = useState<string | null>(null);
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof window === 'undefined') return;
    const take = () => {
      const fragment = new URLSearchParams(window.location.hash.slice(1));
      if (!fragment.has('token')) return;
      const candidate = fragment.get('token');
      window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search);
      setToken(candidate && /^[A-Za-z0-9_-]{43}$/.test(candidate) ? candidate : null);
    };
    take();
    window.addEventListener('hashchange', take);
    return () => window.removeEventListener('hashchange', take);
  }, []);
  return token;
}

function errorCopy(error: unknown, invalidLink: StringKey): StringKey {
  if (error instanceof NetworkError) return 'errorNetwork';
  if (!(error instanceof ApiError)) return 'errorGeneric';
  if (error.status === 429) return 'accountMailRateLimited';
  switch (error.code) {
    case 'ACCOUNT_EMAIL_UNAVAILABLE': return 'accountMailUnavailable';
    case 'INVALID_CREDENTIALS': return 'wrongCredentials';
    case 'REAUTHENTICATION_REQUIRED': return 'verificationReauth';
    case 'RECOVERY_LINK_INVALID':
    case 'VERIFICATION_LINK_INVALID': return invalidLink;
    default: return 'errorGeneric';
  }
}

export function useRecoveryAction(invalidLink: StringKey = 'errorGeneric') {
  const attemptKey = useRef<string | null>(null);
  const pending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<StringKey>();

  function edit() {
    attemptKey.current = null;
    setError(undefined);
  }

  async function run(action: (idempotencyKey: string) => Promise<unknown>) {
    if (pending.current) return false;
    pending.current = true;
    setBusy(true);
    setError(undefined);
    attemptKey.current ??= newIdempotencyKey();
    try {
      await action(attemptKey.current);
      attemptKey.current = null;
      return true;
    } catch (cause) {
      setError(errorCopy(cause, invalidLink));
      return false;
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return { busy, edit, error, run };
}
