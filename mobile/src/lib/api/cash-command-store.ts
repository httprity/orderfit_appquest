import { deleteDeviceValue, getDeviceValue, setDeviceValue } from '@/lib/device-store';

import { newIdempotencyKey } from '@/lib/api/client';

/**
 * Durable identity for cash writes: expected obligations, actual postings, unallocated cash,
 * obligation settlements, cancellation-flow postings, and corrections/reversals.
 *
 * The server deduplicates cash writes by (business, actor, Idempotency-Key) and replays the
 * original record for the same key and body. A key that only lives in component state is lost
 * when a response goes missing and the user closes the sheet or reloads, and a fresh key would
 * then record the same money twice. Each user/business therefore has one persisted command slot:
 * the exact command is stored before transmission and cleared only once the server has answered
 * definitively. While a slot is occupied, a different cash write is refused until the pending
 * one is replayed with its original key, which returns the original record if it was committed.
 */
export type CashCommandKind =
  | 'expected' | 'correct' | 'posted' | 'reverse' | 'unallocated' | 'settle' | 'flow_posting';

export type CashCommandInput = {
  readonly kind: CashCommandKind;
  readonly targetId: string | null;
  readonly body: unknown;
};

export type PendingCashCommand = CashCommandInput & {
  readonly userScope: string;
  readonly businessId: string;
  readonly key: string;
  readonly createdAt: string;
};

export type PrepareResult =
  | { readonly status: 'ready'; readonly command: PendingCashCommand }
  | { readonly status: 'blocked'; readonly pending: PendingCashCommand };

const KINDS: readonly CashCommandKind[] = [
  'expected', 'correct', 'posted', 'reverse', 'unallocated', 'settle', 'flow_posting',
];

function storageKey(userScope: string, businessId: string): string {
  const encode = (segment: string) => segment.replace(/[^A-Za-z0-9-]/g, (c) =>
    `_${c.charCodeAt(0).toString(16).padStart(4, '0')}`,
  );
  return `orderfit.cashcmd.v1.${encode(userScope)}.${encode(businessId)}`;
}

function stableJson(value: unknown): string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(stableJson).join(',')}]`;
  const obj = value as Record<string, unknown>;
  const keys = Object.keys(obj).filter((k) => obj[k] !== undefined).sort();
  return `{${keys.map((k) => `${JSON.stringify(k)}:${stableJson(obj[k])}`).join(',')}}`;
}

export function sameCashCommand(a: CashCommandInput, b: CashCommandInput): boolean {
  return a.kind === b.kind && (a.targetId ?? null) === (b.targetId ?? null) &&
    stableJson(a.body) === stableJson(b.body);
}

// Serializes read-modify-write of the slot within this page so two rapid submissions
// cannot both observe an empty slot.
let queue: Promise<unknown> = Promise.resolve();
function serialized<T>(work: () => Promise<T>): Promise<T> {
  const run = queue.then(work, work);
  queue = run.catch(() => undefined);
  return run;
}

async function read(userScope: string, businessId: string): Promise<PendingCashCommand | null> {
  if (!userScope || !businessId) return null;
  const raw = await getDeviceValue(storageKey(userScope, businessId));
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as PendingCashCommand;
    if (
      parsed &&
      parsed.userScope === userScope &&
      parsed.businessId === businessId &&
      KINDS.includes(parsed.kind) &&
      typeof parsed.key === 'string' &&
      parsed.key.length > 0
    ) {
      return parsed;
    }
  } catch {
    // Unreadable slot: fall through. It cannot be replayed safely without its body.
  }
  return null;
}

export function getPendingCashCommand(userScope: string, businessId: string): Promise<PendingCashCommand | null> {
  return serialized(() => read(userScope, businessId));
}

/**
 * Persist the exact command before it is sent. The same command reuses its stored key;
 * a different command is refused while another one is unresolved.
 */
export function prepareCashCommand(
  userScope: string,
  businessId: string,
  input: CashCommandInput,
): Promise<PrepareResult> {
  return serialized(async () => {
    if (!userScope || !businessId) throw new Error('A signed-in business is required for cash writes.');
    const existing = await read(userScope, businessId);
    if (existing) {
      return sameCashCommand(existing, input)
        ? { status: 'ready', command: existing }
        : { status: 'blocked', pending: existing };
    }
    const command: PendingCashCommand = {
      userScope,
      businessId,
      kind: input.kind,
      targetId: input.targetId ?? null,
      body: input.body,
      key: newIdempotencyKey(),
      createdAt: new Date().toISOString(),
    };
    await setDeviceValue(storageKey(userScope, businessId), JSON.stringify(command));
    return { status: 'ready', command };
  });
}

/** Clear the slot once the server has answered definitively for this key. */
export function clearCashCommand(userScope: string, businessId: string, expectedKey: string): Promise<void> {
  return serialized(async () => {
    if (!userScope || !businessId) return;
    const existing = await read(userScope, businessId);
    if (existing && existing.key !== expectedKey) return;
    await deleteDeviceValue(storageKey(userScope, businessId));
  });
}
