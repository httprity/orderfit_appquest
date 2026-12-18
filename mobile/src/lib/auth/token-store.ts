import { deleteDeviceValue, getDeviceValue, setDeviceValue } from '@/lib/device-store';
import { Platform } from 'react-native';

/** Session tokens are persisted in the device keychain or keystore. */
const KEY = 'orderfit.session';

let cached: string | null | undefined;
const WEB_SESSION_MARKER = 'cookie-session';

// Remove bearer credentials left by older web builds. Browsers now keep the
// session only in the API's HttpOnly cookie.
if (Platform.OS === 'web' && typeof localStorage !== 'undefined') {
  localStorage.removeItem(KEY);
}

export async function getToken(): Promise<string | null> {
  if (Platform.OS === 'web') return WEB_SESSION_MARKER;
  if (cached !== undefined) return cached;
  const storedToken = await getDeviceValue(KEY);
  if (cached === undefined) cached = storedToken;
  return cached;
}

export function isCurrentToken(token: string): boolean {
  if (Platform.OS === 'web') return token === WEB_SESSION_MARKER;
  return cached === token;
}

export async function setToken(token: string): Promise<void> {
  if (Platform.OS === 'web') return;
  await setDeviceValue(KEY, token);
  cached = token;
}

export async function clearToken(): Promise<void> {
  if (Platform.OS === 'web') return;
  cached = null;
  await deleteDeviceValue(KEY);
}
