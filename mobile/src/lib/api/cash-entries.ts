import { cashForecastKey, cashObligationHistoryKey, cashPostingsKey } from '@/lib/api/cash-query-keys';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import {
  clearCashCommand,
  getPendingCashCommand,
  prepareCashCommand,
  type CashCommandInput,
  type PendingCashCommand,
} from '@/lib/api/cash-command-store';
import { ApiError, get, mutate } from '@/lib/api/client';
import { useBusinessId } from '@/lib/api/hooks';
import { useSession } from '@/lib/auth/session';
import type { components } from '@/lib/api/mobile-generated-api';

type Schema = components['schemas'];
export type CashObligation = Schema['CashObligationView'];
export type CashPosting = Schema['CashPostingView'];
export type CashWriteResult =
  | CashObligation | CashPosting | Schema['SettlementReceiptView'] | Schema['CancellationFlowPostingReceiptView'];

export type CashEntryCommand =
  | { kind: 'expected'; body: Schema['RecordCashObligation'] }
  | { kind: 'unallocated'; body: Schema['RecordUnallocatedCash'] }
  | { kind: 'settle'; id: string; body: Schema['RecordSettlement'] }
  | { kind: 'flow_posting'; id: string; body: Schema['RecordCancellationFlowPosting'] }
  | { kind: 'correct'; id: string; body: Schema['CorrectCashObligation'] }
  | { kind: 'posted'; body: Schema['RecordCashPosting'] }
  | { kind: 'reverse'; id: string; body: Schema['ReverseCashPosting'] };

export function useCashObligationHistory() {
  const b = useBusinessId();
  return useInfiniteQuery({
    queryKey: cashObligationHistoryKey(b),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) => get<Schema['CashObligationPage']>(
      `/businesses/${b}/cash-obligations/history${pageParam ? `?cursor=${encodeURIComponent(pageParam)}` : ''}`,
      signal,
    ),
    getNextPageParam: (lastPage) => lastPage.next_cursor,
  });
}

/** Thrown when another cash write from this browser is still unresolved. */
export class PendingCashCommandError extends Error {
  constructor(readonly pending: PendingCashCommand) {
    super('An earlier cash entry has not been confirmed yet.');
    this.name = 'PendingCashCommandError';
  }
}

/** A 4xx (other than timeout/rate limit) means the server did not record this command. */
function isDefinitiveRejection(error: unknown): boolean {
  return error instanceof ApiError && error.status >= 400 && error.status < 500 &&
    error.status !== 408 && error.status !== 429;
}

export const cashCommandKey = (userScope: string, b: string) => ['cash-command', userScope, b] as const;

function send(b: string, command: PendingCashCommand): Promise<CashWriteResult> {
  const path = `/businesses/${b}`;
  const o = { idempotencyKey: command.key };
  switch (command.kind) {
    case 'expected':
      return mutate<CashObligation>(`${path}/cash-obligations`, 'POST', command.body, o);
    case 'correct':
      return mutate<CashObligation>(`${path}/cash-obligations/${command.targetId}/corrections`, 'POST', command.body, o);
    case 'posted':
      return mutate<CashPosting>(`${path}/cash-postings`, 'POST', command.body, o);
    case 'reverse':
      return mutate<CashPosting>(`${path}/cash-postings/${command.targetId}/reversals`, 'POST', command.body, o);
    case 'unallocated':
      return mutate<CashPosting>(`${path}/cash-postings/unallocated`, 'POST', command.body, o);
    case 'settle':
      return mutate<CashWriteResult>(`${path}/obligations/${command.targetId}/settlements`, 'POST', command.body, o);
    case 'flow_posting':
      return mutate<CashWriteResult>(`${path}/cancellation-flows/${command.targetId}/postings`, 'POST', command.body, o);
  }
}

/** Send a stored command with its original key, then clear the slot only on a definitive answer. */
async function settle(userScope: string, b: string, command: PendingCashCommand) {
  try {
    const result = await send(b, command);
    await clearCashCommand(userScope, b, command.key);
    return result;
  } catch (error) {
    if (isDefinitiveRejection(error)) await clearCashCommand(userScope, b, command.key);
    throw error;
  }
}

function toInput(command: CashEntryCommand): CashCommandInput {
  return {
    kind: command.kind,
    targetId: 'id' in command ? command.id : null,
    body: command.body,
  };
}

function useCashScope() {
  const b = useBusinessId();
  const { state } = useSession();
  const userScope = state.status === 'signed-in' ? state.userId : '';
  const qc = useQueryClient();
  const invalidate = async () => {
    const keys = [
      cashForecastKey(b), cashObligationHistoryKey(b), cashPostingsKey(b), cashCommandKey(userScope, b),
      ...['mobile-obligations', 'order-review', 'order', 'orders', 'cash-settings',
        'order-coverage', 'mobile-evaluation', 'cancellation-flows', 'order-cancellations'].map((key) => [key, b]),
    ];
    await Promise.all(keys.map((queryKey) => qc.invalidateQueries({ queryKey })));
  };
  return { b, userScope, invalidate };
}

/**
 * Record a standalone cash write. The exact command and its key are persisted before sending,
 * so a lost response, closed sheet or reload replays the same key instead of minting a new one.
 */
export function useSaveCashEntry() {
  const { b, userScope, invalidate } = useCashScope();
  return useMutation<CashWriteResult, Error, CashEntryCommand>({
    mutationFn: async (command) => {
      const prepared = await prepareCashCommand(userScope, b, toInput(command));
      if (prepared.status === 'blocked') throw new PendingCashCommandError(prepared.pending);
      return settle(userScope, b, prepared.command);
    },
    onSettled: invalidate,
  });
}

/** The unresolved cash write for this user and business, if any. */
export function usePendingCashCommand() {
  const { b, userScope } = useCashScope();
  return useQuery({
    queryKey: cashCommandKey(userScope, b),
    queryFn: () => getPendingCashCommand(userScope, b),
    enabled: !!userScope,
  });
}

/** Replay the unresolved cash write with its original key to recover its outcome. */
export function useResumeCashCommand() {
  const { b, userScope, invalidate } = useCashScope();
  return useMutation<CashWriteResult | null, Error, void>({
    mutationFn: async () => {
      const pending = await getPendingCashCommand(userScope, b);
      return pending ? settle(userScope, b, pending) : null;
    },
    onSettled: invalidate,
  });
}
