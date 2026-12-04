import { cashForecastKey, cashObligationHistoryKey, cashPostingsKey } from '@/lib/api/cash-query-keys';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { get, mutate } from '@/lib/api/client';
import { useBusinessId } from '@/lib/api/hooks';
import type { components } from '@/lib/api/mobile-generated-api';

type Schema = components['schemas'];
export type CashObligation = Schema['CashObligationView'];
export type CashPosting = Schema['CashPostingView'];

export type CashEntryCommand =
  | { kind: 'expected'; body: Schema['RecordCashObligation'] }
  | { kind: 'correct'; id: string; body: Schema['CorrectCashObligation'] }
  | { kind: 'posted'; body: Schema['RecordCashPosting'] }
  | { kind: 'reverse'; id: string; body: Schema['ReverseCashPosting'] };

export function useCashObligationHistory() {
  const b = useBusinessId();
  return useQuery({
    queryKey: cashObligationHistoryKey(b),
    queryFn: () => get<CashObligation[]>(`/businesses/${b}/cash-obligations`),
  });
}

export function useSaveCashEntry() {
  const b = useBusinessId();
  const qc = useQueryClient();
  return useMutation<CashObligation | CashPosting, Error, { command: CashEntryCommand; key: string }>({
    mutationFn: ({ command, key }) => {
      const path = `/businesses/${b}`;
      switch (command.kind) {
        case 'expected':
          return mutate<CashObligation>(`${path}/cash-obligations`, 'POST', command.body, { idempotencyKey: key });
        case 'correct':
          return mutate<CashObligation>(`${path}/cash-obligations/${command.id}/corrections`, 'POST', command.body, { idempotencyKey: key });
        case 'posted':
          return mutate<CashPosting>(`${path}/cash-postings`, 'POST', command.body, { idempotencyKey: key });
        case 'reverse':
          return mutate<CashPosting>(`${path}/cash-postings/${command.id}/reversals`, 'POST', command.body, { idempotencyKey: key });
      }
    },
    onSettled: async () => {
      const keys = [
        cashForecastKey(b), cashObligationHistoryKey(b), cashPostingsKey(b),
        ...['mobile-obligations', 'order-review', 'order', 'orders', 'cash-settings',
          'order-coverage', 'mobile-evaluation'].map((key) => [key, b]),
      ];
      await Promise.all(keys.map((queryKey) => qc.invalidateQueries({ queryKey })));
    },
  });
}
