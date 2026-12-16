import { useMemo } from 'react';

import { useMockCustomers } from '@/lib/api/hooks';

/** Display names for demo fixtures. Live orders include their customer name. */
export function useCustomerNames(): Record<string, string> {
  const { data } = useMockCustomers();
  return useMemo(() => Object.fromEntries(data?.items.map(({ id, name }) => [id, name]) ?? []), [data]);
}
