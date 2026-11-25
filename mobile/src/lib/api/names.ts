import { useCustomers } from '@/lib/api/hooks';

/** Customer ID to display name, shared with the draft form and register. */
export function useCustomerNames(): Record<string, string> {
  const customers = useCustomers();
  return Object.fromEntries(customers.data?.items.map(({ id, name }) => [id, name]) ?? []);
}
