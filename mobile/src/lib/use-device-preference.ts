import * as SecureStore from 'expo-secure-store';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';

/** Persists a single device display setting. The first allowed value is the default. */
export function useDevicePreference<T extends string>(key: string, choices: readonly T[]) {
  const [value, setValue] = useState<T | null>(null);
  const pendingWrite = useRef(Promise.resolve());

  useEffect(() => {
    let active = true;
    async function restore() {
      let restored = choices[0];
      try {
        const raw = Platform.OS === 'web' ? globalThis.localStorage?.getItem(key) : await SecureStore.getItemAsync(key);
        restored = choices.find((choice) => choice === raw) ?? restored;
      } catch {
        // Restricted storage still allows in-session preferences.
      }
      if (active) setValue(restored);
    }
    void restore();
    return () => { active = false; };
  }, [key, choices]);

  const select = useCallback((next: T) => {
    setValue(next);
    pendingWrite.current = pendingWrite.current.then(async () => {
      if (Platform.OS === 'web') globalThis.localStorage?.setItem(key, next);
      else await SecureStore.setItemAsync(key, next);
    }).catch(() => undefined);
  }, [key]);

  return [value ?? choices[0], select, value !== null] as const;
}
