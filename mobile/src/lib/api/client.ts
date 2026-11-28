import { randomUUID } from 'expo-crypto';

import { getToken, isCurrentToken } from '@/lib/auth/token-store';
import { config } from '@/lib/config';

/**
 * Typed fetch wrapper for the OrderFit API, ported from web/lib/orderfit-api.ts.
 *
 * Differences from the web client:
 * - Auth is `Authorization: Bearer <token>` from SecureStore, not an HttpOnly cookie.
 * - No CSRF round-trip. CSRF only defends cookie sessions; the backend must accept Bearer
 *   writes without it (task BE-01). Until BE-01 lands, live writes fail with CSRF_REJECTED.
 *
 * Kept from the web client: every write carries an Idempotency-Key, and a write whose
 * response was lost reuses the same key on retry (pass `idempotencyKey` back in).
 */
export type ErrorEnvelope = { error?: { code?: string; message?: string } };

export class ApiError extends Error {
  constructor(message: string, readonly code: string, readonly status: number) {
    super(message);
    this.name = 'ApiError';
  }
}

/** No HTTP answer (offline, DNS, reset, timeout). The outcome of a write is unknown. */
export class NetworkError extends Error {
  constructor(message = 'The network request did not complete.') {
    super(message);
    this.name = 'NetworkError';
  }
}

type SessionExpiredListener = () => void;
const listeners = new Set<SessionExpiredListener>();

/** The session provider subscribes here to sign the user out on 401. */
export function onSessionExpired(listener: SessionExpiredListener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function isSessionExpired(status: number, code: string) {
  return (status === 401 && code !== 'INVALID_CREDENTIALS') || (status === 403 && code === 'SESSION_REAUTH_REQUIRED');
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  decode?: (response: Response) => Promise<T>,
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  const token = headers.has('Authorization') ? null : await getToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`${config.apiUrl}/api/v1${path}`, {
      ...init,
      headers,
      signal: init.signal ?? AbortSignal.timeout(config.requestTimeoutMs),
    });
  } catch {
    throw new NetworkError();
  }

  if (response.ok && decode) return decode(response);
  const body = (await response.json().catch(() => ({}))) as T & ErrorEnvelope;
  if (!response.ok) {
    const code = body?.error?.code ?? 'REQUEST_FAILED';
    if (token && isSessionExpired(response.status, code) && isCurrentToken(token)) {
      listeners.forEach((fn) => fn());
    }
    const fallback =
      response.status >= 500
        ? 'The service is temporarily unavailable. Retry the same action when it recovers.'
        : `Request failed (${response.status})`;
    throw new ApiError(body?.error?.message ?? fallback, code, response.status);
  }
  return body;
}

export function get<T>(path: string, signal?: AbortSignal, headers?: Record<string, string>): Promise<T> {
  return request<T>(path, { signal, headers });
}

export function getPdf(path: string, headers: Record<string, string>): Promise<ArrayBuffer> {
  return request(path, { headers, cache: 'no-store' }, (response) => {
    if (!response.headers.get('content-type')?.startsWith('application/pdf')) {
      throw new ApiError('The report is temporarily unavailable.', 'REPORT_UNAVAILABLE', 502);
    }
    return response.arrayBuffer();
  });
}

export type WriteOptions = { idempotencyKey?: string; headers?: Record<string, string> };

export function newIdempotencyKey(): string {
  return randomUUID();
}

export function mutate<T>(
  path: string,
  method: 'POST' | 'PATCH',
  body: unknown,
  { idempotencyKey = newIdempotencyKey(), headers }: WriteOptions = {},
): Promise<T> {
  return request<T>(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
    headers: {
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      'Idempotency-Key': idempotencyKey,
      ...headers,
    },
  });
}
