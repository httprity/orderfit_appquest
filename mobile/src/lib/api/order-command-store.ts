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

function storageKey(userScope: string, businessId: string, orderId: string, op: OrderCommandOp): string {
  const clean = (v: string) => v.replace(/[^A-Za-z0-9_@.-]/g, '_');
  return `orderfit.cmd.${clean(userScope)}.${clean(businessId)}.${clean(orderId)}.${op}`;
}

async function readRaw(k: string): Promise<string | null> {
  if (Platform.OS === 'web') {
    return globalThis.localStorage?.getItem(k) ?? null;
  }
  return SecureStore.getItemAsync(k);
}

async function writeRaw(k: string, value: string): Promise<void> {
  if (Platform.OS === 'web') {
    globalThis.localStorage?.setItem(k, value);
    return;
  }
  await SecureStore.setItemAsync(k, value);
}

async function deleteRaw(k: string): Promise<void> {
  if (Platform.OS === 'web') {
    globalThis.localStorage?.removeItem(k);
    return;
  }
  await SecureStore.deleteItemAsync(k);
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
  const cached = memory.get(k);
  if (cached) {
    return cached.userScope === userScope && cached.businessId === businessId
      ? (cached as PendingOrderCommand<TBody>)
      : null;
  }
  const raw = await readRaw(k);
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
      memory.set(k, parsed);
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
  memory.set(k, next);
  await writeRaw(k, JSON.stringify(next));
  return next;
}

export async function clearOrderCommand(
  userScope: string,
  businessId: string,
  orderId: string,
  operation: OrderCommandOp,
): Promise<void> {
  if (!userScope || !businessId || !orderId) return;
  const k = storageKey(userScope, businessId, orderId, operation);
  memory.delete(k);
  await deleteRaw(k);
}
