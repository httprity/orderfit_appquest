import { useQuery } from '@tanstack/react-query';

import { useBusinessId } from '@/lib/api/hooks';
import { orderfitApi } from '@/lib/api/orderfit';
import { config } from '@/lib/config';
import { readMockCashSettings } from '@/lib/mock/cash-settings';

export const cashSettingsKey = (business: string) => ['cash-settings', business];

export function useCashSettings() {
  const business = useBusinessId();
  return useQuery({
    queryKey: cashSettingsKey(business),
    queryFn: async () => config.dataMode === 'mock' ? readMockCashSettings(business) : orderfitApi.cashSettings(business),
    refetchOnWindowFocus: false,
  });
}
