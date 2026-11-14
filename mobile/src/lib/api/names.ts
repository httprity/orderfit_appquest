import { useRecords } from '@/lib/api/hooks';

/** customer id -> name, from the customers register (display only). */
export function useCustomerNames(): Record<string, string> {
  const q = useRecords('customers');
  const out: Record<string, string> = {};
  for (const it of q.data?.items ?? []) {
    const c = it as unknown as { id: string; customer: { name: string } };
    out[c.id] = c.customer.name;
  }
  return out;
}
