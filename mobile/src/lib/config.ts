/**
 * Runtime configuration from EXPO_PUBLIC_* variables (see mobile/.env.example).
 *
 * dataMode "mock" serves screens from src/lib/mock so the frontend role can build UI before
 * the backend mobile endpoints exist. "live" calls the FastAPI backend at apiUrl.
 * A production bundle with no explicit mode uses the hosted API. Never put secrets in
 * EXPO_PUBLIC_* variables: they ship inside the app bundle.
 */
export type DataMode = 'mock' | 'live';

export const hostedApiUrl = 'https://orderfit-api.onrender.com';
const localApiUrl = 'http://127.0.0.1:8001';

export function resolveDataMode(requested: string | undefined, nodeEnv: string | undefined): DataMode {
  if (requested === 'live') return 'live';
  if (requested === 'mock') return 'mock';
  return nodeEnv === 'production' ? 'live' : 'mock';
}

export function resolveApiUrl(requested: string | undefined, mode: DataMode): string {
  const configured = requested?.trim().replace(/\/+$/, '');
  if (configured) return configured;
  return mode === 'live' ? hostedApiUrl : localApiUrl;
}

const dataMode = resolveDataMode(process.env.EXPO_PUBLIC_DATA_MODE, process.env.NODE_ENV);

export const config = {
  apiUrl: resolveApiUrl(process.env.EXPO_PUBLIC_API_URL, dataMode),
  dataMode,
  requestTimeoutMs: 15000,
} as const;
