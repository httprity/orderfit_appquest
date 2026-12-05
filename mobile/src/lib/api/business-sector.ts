import { useQuery } from '@tanstack/react-query';
import { config } from '@/lib/config';
import { defaultSector, mockSectorProfiles } from '@/lib/sectors';
import { get } from './client';
import { useBusinessId } from './hooks';

export function useSectorProfile() {
  const id = useBusinessId();
  return useQuery({
    queryKey: ['sector', id],
    queryFn: () =>
      config.dataMode === 'mock'
        ? Promise.resolve({ sector: mockSectorProfiles.get(id) ?? defaultSector })
        : get<{ sector: string }>('/businesses/' + id + '/sector'),
  });
}
