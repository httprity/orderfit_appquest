/**
 * Runtime configuration from EXPO_PUBLIC_* variables (see mobile/.env.example).
 *
 * dataMode "mock" serves screens from src/lib/mock so the frontend role can build UI before
 * the backend mobile endpoints exist. "live" calls the FastAPI backend at apiUrl.
 * A production bundle with no explicit mode uses the hosted API. Never put secrets in
 * EXPO_PUBLIC_* variables: they ship inside the app bundle.
 */
export type DataMode = 'mock' | 'live';

export const hostedApiUrl = 'https://54.206.191.253.sslip.io';
const localApiUrl = 'http://127.0.0.1:8001';

/**
 * Production bundles are always live: synthetic sign-in, finances and carrier previews cannot be
 * switched on by a stray EXPO_PUBLIC_DATA_MODE=mock. An isolated test export can still opt in by
 * also setting EXPO_PUBLIC_ALLOW_MOCK_BUILD=1. Development servers keep the mock default.
 */
export function resolveDataMode(
  requested: string | undefined,
  nodeEnv: string | undefined,
  allowMockBuild?: string,
): DataMode {
  if (requested === 'live') return 'live';
  if (nodeEnv === 'production') return requested === 'mock' && allowMockBuild === '1' ? 'mock' : 'live';
  return 'mock';
}

export function resolveApiUrl(requested: string | undefined, mode: DataMode): string {
  const configured = requested?.trim().replace(/\/+$/, '');
  if (configured) return configured;
  return mode === 'live' ? hostedApiUrl : localApiUrl;
}

export function resolveBrowserApiUrl(requested: string | undefined, mode: DataMode): string {
  const configured = requested?.trim().replace(/\/+$/, '');
  if (configured) return configured;
  return mode === 'live' ? '' : localApiUrl;
}

const dataMode = resolveDataMode(
  process.env.EXPO_PUBLIC_DATA_MODE,
  process.env.NODE_ENV,
  process.env.EXPO_PUBLIC_ALLOW_MOCK_BUILD,
);

export const config = {
  apiUrl: resolveApiUrl(process.env.EXPO_PUBLIC_API_URL, dataMode),
  dataMode,
  requestTimeoutMs: 15000,
} as const;
