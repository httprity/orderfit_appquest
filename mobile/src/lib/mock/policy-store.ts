/**
 * MOCK SERVER storage for the business advance-payment policy (EXPO_PUBLIC_DATA_MODE=mock).
 *
 * The backend business profile has no advance-policy field yet, so the mock server keeps it
 * per business on the device: localStorage on web, the keystore on native. It therefore
 * survives sign-out, sign-in and reloads, like a server record would. Screens reach it only
 * through hooks.ts.
 */
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

import type { AdvancePolicy } from '@/lib/mock/order-fitting';

export type StoredPolicy = { readonly policy: AdvancePolicy; readonly version: number; readonly updatedAt: string | null };

const key = (businessId: string) => `orderfit.mock.advance-policy.${businessId.replace(/[^A-Za-z0-9_-]/g, '')}`;
const memory = new Map<string, StoredPolicy>();
const UNSPECIFIED: StoredPolicy = { policy: { kind: 'unspecified' }, version: 0, updatedAt: null };

function parse(raw: string | null): StoredPolicy | null {
  if (!raw) return null;
  try {
    const v = JSON.parse(raw) as StoredPolicy;
    const p = v.policy;
    const ok = p && (p.kind === 'flexible' || p.kind === 'none' || p.kind === 'unspecified' || (p.kind === 'limited' && Number.isInteger(p.maxBps) && p.maxBps >= 0 && p.maxBps <= 10000));
    return ok && Number.isInteger(v.version) ? v : null;
  } catch {
    return null;
  }
}

export async function readPolicy(businessId: string): Promise<StoredPolicy> {
  const cached = memory.get(businessId);
  if (cached) return cached;
  const raw = Platform.OS === 'web' ? globalThis.localStorage?.getItem(key(businessId)) ?? null : await SecureStore.getItemAsync(key(businessId));
  const value = parse(raw) ?? UNSPECIFIED;
  memory.set(businessId, value);
  return value;
}

/** Optimistic concurrency like the server: the caller sends the version it read. */
export async function writePolicy(businessId: string, policy: AdvancePolicy, expectedVersion: number): Promise<StoredPolicy> {
  const current = await readPolicy(businessId);
  if (current.version !== expectedVersion) throw new Error('VERSION_CONFLICT');
  const next: StoredPolicy = { policy, version: current.version + 1, updatedAt: new Date().toISOString() };
  const raw = JSON.stringify(next);
  if (Platform.OS === 'web') globalThis.localStorage?.setItem(key(businessId), raw);
  else await SecureStore.setItemAsync(key(businessId), raw);
  memory.set(businessId, next);
  return next;
}
