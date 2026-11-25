/**
 * Runtime configuration from EXPO_PUBLIC_* variables (see mobile/.env.example).
 *
 * dataMode "mock" serves screens from src/lib/mock so the frontend role can build UI before
 * the backend mobile endpoints exist (Cerebloom's mock/live adapter pattern). "live" calls
 * the FastAPI backend at apiUrl. Never put secrets in EXPO_PUBLIC_* variables: they ship
 * inside the app bundle.
 */
export type DataMode = 'mock' | 'live';

export const config = {
  apiUrl: (process.env.EXPO_PUBLIC_API_URL ?? 'http://127.0.0.1:8001').trim().replace(/\/+$/, ''),
  dataMode: (process.env.EXPO_PUBLIC_DATA_MODE === 'live' ? 'live' : 'mock') as DataMode,
  requestTimeoutMs: 15000,
} as const;
