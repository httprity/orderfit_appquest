import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

import { clearWebSessionToken, readWebSessionToken, writeWebSessionToken } from '@/lib/auth/web-session';

/**
 * The OrderFit session token. Native builds keep it in the device keychain/keystore.
 * Expo web keeps it in sessionStorage so a reload stays signed in, and the tab close
 * drops it. It is never written to localStorage, logs, or URLs.
 */
const KEY = 'orderfit.session';

let cached: string | null | undefined;

function webStorage(): Storage | null {
  if (Platform.OS !== 'web') return null;
  try {
    return globalThis.sessionStorage ?? null;
  } catch {
    return null;
  }
}

export async function getToken(): Promise<string | null> {
  if (cached !== undefined) return cached;
  if (Platform.OS === 'web') {
    cached = readWebSessionToken(webStorage());
    return cached;
  }
  const storedToken = await SecureStore.getItemAsync(KEY);
  if (cached === undefined) cached = storedToken;
  return cached;
}

export function isCurrentToken(token: string): boolean {
  return cached === token;
}

export async function setToken(token: string): Promise<void> {
  if (Platform.OS === 'web') writeWebSessionToken(webStorage(), token);
  else await SecureStore.setItemAsync(KEY, token);
  cached = token;
}

export async function clearToken(): Promise<void> {
  cached = null;
  if (Platform.OS === 'web') clearWebSessionToken(webStorage());
  else await SecureStore.deleteItemAsync(KEY);
}
