import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';

/** Native builds use the keychain. The web export uses localStorage because SecureStore has no browser implementation. */
function browserStore(): Storage | null {
  return typeof localStorage === 'undefined' ? null : localStorage;
}

export async function getDeviceValue(key: string): Promise<string | null> {
  if (Platform.OS !== 'web') return SecureStore.getItemAsync(key);
  return browserStore()?.getItem(key) ?? null;
}

export async function setDeviceValue(key: string, value: string): Promise<void> {
  if (Platform.OS !== 'web') {
    await SecureStore.setItemAsync(key, value);
    return;
  }
  const store = browserStore();
  if (!store) throw new Error('Browser storage is unavailable.');
  store.setItem(key, value);
}

export async function deleteDeviceValue(key: string): Promise<void> {
  if (Platform.OS !== 'web') {
    await SecureStore.deleteItemAsync(key);
    return;
  }
  browserStore()?.removeItem(key);
}
