import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

/**
 * The OrderFit session token, kept in the device keychain/keystore. Never in AsyncStorage,
 * logs or URLs. The Applink subscriberId and any OTP reference never reach the app at all:
 * they stay on the backend.
 */
const KEY = 'orderfit.session';

let cached: string | null | undefined;

export async function getToken(): Promise<string | null> {
  if (cached !== undefined) return cached;
  const storedToken = Platform.OS === 'web' ? null : await SecureStore.getItemAsync(KEY);
  if (cached === undefined) cached = storedToken;
  return cached;
}

export function isCurrentToken(token: string): boolean {
  return cached === token;
}

export async function setToken(token: string): Promise<void> {
  if (Platform.OS !== 'web') await SecureStore.setItemAsync(KEY, token);
  cached = token;
}

export async function clearToken(): Promise<void> {
  cached = null;
  if (Platform.OS !== 'web') await SecureStore.deleteItemAsync(KEY);
}
