import { deleteDeviceValue, getDeviceValue, setDeviceValue } from '@/lib/device-store';

/** Session tokens are persisted in the device keychain or keystore. */
const KEY = 'orderfit.session';

let cached: string | null | undefined;

export async function getToken(): Promise<string | null> {
  if (cached !== undefined) return cached;
  const storedToken = await getDeviceValue(KEY);
  if (cached === undefined) cached = storedToken;
  return cached;
}

export function isCurrentToken(token: string): boolean {
  return cached === token;
}

export async function setToken(token: string): Promise<void> {
  await setDeviceValue(KEY, token);
  cached = token;
}

export async function clearToken(): Promise<void> {
  cached = null;
  await deleteDeviceValue(KEY);
}
