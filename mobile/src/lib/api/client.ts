import { randomUUID } from 'expo-crypto';
import { Platform } from 'react-native';

import { getToken, isCurrentToken } from '@/lib/auth/token-store';
import { config, resolveBrowserApiUrl } from '@/lib/config';

/** Bearer-authenticated mobile API client. Reuse the idempotency key when retrying a write. */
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
let webCsrfToken: string | null = null;

export function setWebCsrfToken(token: string | null): void {
  webCsrfToken = token;
}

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
  timeoutMs: number = config.requestTimeoutMs,
): Promise<T> {
  const controller = new AbortController();
  const upstream = init.signal;
  const abort = () => controller.abort();
  if (upstream?.aborted) abort();
  upstream?.addEventListener('abort', abort, { once: true });
  const timeout = setTimeout(abort, timeoutMs);
  try {
    return await requestWithSignal(path, { ...init, signal: controller.signal }, decode);
  } catch (error) {
    if (controller.signal.aborted && !upstream?.aborted) throw new NetworkError();
    throw error;
  } finally {
    clearTimeout(timeout);
    upstream?.removeEventListener('abort', abort);
  }
}

async function requestWithSignal<T>(
  path: string,
  init: RequestInit,
  decode?: (response: Response) => Promise<T>,
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  const token = headers.has('Authorization') ? null : await getToken();
  const isWeb = Platform.OS === 'web';
  const apiUrl = isWeb
    ? resolveBrowserApiUrl(process.env.EXPO_PUBLIC_API_URL, config.dataMode)
    : config.apiUrl;
  if (token && !isWeb) headers.set('Authorization', `Bearer ${token}`);
  if (isWeb && init.method && !['GET', 'HEAD', 'OPTIONS'].includes(init.method.toUpperCase()) && webCsrfToken) {
    headers.set('X-CSRF-Token', webCsrfToken);
  }

  let response: Response;
  try {
    response = await fetch(`${apiUrl}/api/v1${path}`, {
      ...init,
      headers,
      ...(isWeb ? { credentials: 'include' as const } : {}),
    });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new NetworkError();
  }

  if (response.ok && decode) return decode(response);
  const raw = await response.text().catch((error: unknown) => {
    if (init.signal?.aborted) throw error;
    throw new NetworkError();
  });
  let body = {} as T & ErrorEnvelope;
  let parsed = false;
  if (raw) {
    try {
      body = JSON.parse(raw) as T & ErrorEnvelope;
      parsed = true;
    } catch {
      /* Handled below: an error status keeps its fallback message. */
    }
  }
  if (!response.ok) {
    const code = body?.error?.code ?? 'REQUEST_FAILED';
    if (
      isSessionExpired(response.status, code)
      && (isWeb || (token !== null && isCurrentToken(token)))
    ) {
      listeners.forEach((fn) => fn());
    }
    const fallback =
      response.status >= 500
        ? 'The service is temporarily unavailable. Retry the same action when it recovers.'
        : `Request failed (${response.status})`;
    throw new ApiError(body?.error?.message ?? fallback, code, response.status);
  }
  if (response.status === 204 || !raw) return undefined as T;
  // A 2xx that is not JSON (for example a proxy page) is a protocol error, not an empty DTO.
  // It reports as a 5xx so retry-safe writes keep their idempotency key for recovery.
  if (!parsed) throw new ApiError('The service returned an unreadable response.', 'INVALID_RESPONSE', 502);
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

export type WriteOptions = { idempotencyKey?: string; headers?: Record<string, string>; timeoutMs?: number };

export function newIdempotencyKey(): string {
  return randomUUID();
}

export function mutate<T>(
  path: string,
  method: 'POST' | 'PATCH',
  body: unknown,
  { idempotencyKey = newIdempotencyKey(), headers, timeoutMs }: WriteOptions = {},
): Promise<T> {
  return request<T>(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
    headers: {
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      'Idempotency-Key': idempotencyKey,
      ...headers,
    },
  }, undefined, timeoutMs);
}
