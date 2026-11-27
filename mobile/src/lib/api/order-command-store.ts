import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

import { newIdempotencyKey } from '@/lib/api/client';

export type OrderCommandOp = 'update_order' | 'reopen_order' | 'confirm_order' | 'evaluate_order';

export type PendingOrderCommand<TBody = unknown> = {
  readonly userScope: string;
  readonly businessId: string;
  readonly orderId: string;
  readonly operation: OrderCommandOp;
  readonly key: string;
  readonly expectedVersion: number;
  readonly body: TBody;
  readonly createdAt: string;
};

const memory = new Map<string, PendingOrderCommand>();

export function clearBrowserOrderCommands(): void {
  memory.clear();
}

export function removeLegacyBrowserOrderCommands(email: string): void {
  if (Platform.OS !== 'web' || !email) return;
  const prefix = `orderfit.cmd.${email.replace(/[^A-Za-z0-9_@.-]/g, '_')}.`;
  try {
    const storage = globalThis.localStorage;
    if (!storage) return;
    for (let index = storage.length - 1; index >= 0; index -= 1) {
      const key = storage.key(index);
      if (!key?.startsWith(prefix)) continue;
      const value = storage.getItem(key);
      try {
        if (value && JSON.parse(value)?.userScope === email) storage.removeItem(key);
      } catch {
        // An unreadable entry cannot be attributed to the signed-in account.
      }
    }
  } catch {
    // Browser storage may be inaccessible even though the app can sign in.
  }
}

function storageKey(userScope: string, businessId: string, orderId: string, op: OrderCommandOp): string {
  const encode = (segment: string) => segment.replace(/[^A-Za-z0-9-]/g, (c) =>
    `_${c.charCodeAt(0).toString(16).padStart(4, '0')}`,
  );
  return `orderfit.cmd.v2.${encode(userScope)}.${encode(businessId)}.${encode(orderId)}.${op}`;
}

function stableJson(value: unknown): string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`;
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${stableJson(obj[k])}`).join(',')}}`;
}

export async function getPendingOrderCommand<TBody = unknown>(
  userScope: string,
  businessId: string,
  orderId: string,
  operation: OrderCommandOp,
): Promise<PendingOrderCommand<TBody> | null> {
  if (!userScope || !businessId || !orderId) return null;
  const k = storageKey(userScope, businessId, orderId, operation);
  if (Platform.OS === 'web') {
    return (memory.get(k) as PendingOrderCommand<TBody> | undefined) ?? null;
  }
  const raw = await SecureStore.getItemAsync(k);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as PendingOrderCommand<TBody>;
    if (
      parsed &&
      parsed.userScope === userScope &&
      parsed.businessId === businessId &&
      parsed.orderId === orderId &&
      parsed.operation === operation &&
      typeof parsed.key === 'string'
    ) {
      return parsed;
    }
  } catch {
    return null;
  }
  return null;
}

/**
 * Persist an exact versioned command before transmission.
 * Reuses the existing idempotency key when the exact same command is retried;
 * issues a new key when the payload or expectedVersion changed.
 */
export async function prepareOrderCommand<TBody>(input: {
  userScope: string;
  businessId: string;
  orderId: string;
  operation: OrderCommandOp;
  expectedVersion: number;
  body: TBody;
}): Promise<PendingOrderCommand<TBody>> {
  const existing = await getPendingOrderCommand<TBody>(
    input.userScope,
    input.businessId,
    input.orderId,
    input.operation,
  );
  if (
    existing &&
    existing.expectedVersion === input.expectedVersion &&
    stableJson(existing.body) === stableJson(input.body)
  ) {
    return existing;
  }
  const next: PendingOrderCommand<TBody> = {
    userScope: input.userScope,
    businessId: input.businessId,
    orderId: input.orderId,
    operation: input.operation,
    key: newIdempotencyKey(),
    expectedVersion: input.expectedVersion,
    body: input.body,
    createdAt: new Date().toISOString(),
  };
  const k = storageKey(input.userScope, input.businessId, input.orderId, input.operation);
  if (Platform.OS === 'web') {
    memory.set(k, next);
  } else {
    await SecureStore.setItemAsync(k, JSON.stringify(next));
  }
  return next;
}

export async function clearOrderCommand(
  userScope: string,
  businessId: string,
  orderId: string,
  operation: OrderCommandOp,
  expectedKey?: string,
): Promise<void> {
  if (!userScope || !businessId || !orderId) return;
  if (expectedKey && (await getPendingOrderCommand(userScope, businessId, orderId, operation))?.key !== expectedKey) {
    return;
  }
  const k = storageKey(userScope, businessId, orderId, operation);
  if (Platform.OS === 'web') {
    memory.delete(k);
  } else {
    await SecureStore.deleteItemAsync(k);
  }
}
