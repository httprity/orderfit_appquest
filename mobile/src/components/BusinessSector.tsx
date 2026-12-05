import { useMutation } from '@tanstack/react-query';
import { Banner, Button, Card, T } from './ui';
import { mockSectorProfiles, sectors } from '@/lib/sectors';
import { useSectorProfile } from '@/lib/api/business-sector';
import { mutate } from '@/lib/api/client';
import { useBusinessId, useRole } from '@/lib/api/hooks';
import { config } from '@/lib/config';

export function SectorPicker({
  value,
  onChange,
  disabled,
}: {
  value: string;
  onChange: (s: string) => void;
  disabled?: boolean;
}) {
  return (
    <Card>
      <T>Business sector</T>
      {Object.entries(sectors).map(([id, s]) => (
        <Button
          key={id}
          label={s.label + (id === value ? ' ✓' : '')}
          variant={id === value ? 'primary' : 'outline'}
          disabled={disabled}
          onPress={() => onChange(id)}
        />
      ))}
    </Card>
  );
}
export function BusinessSector() {
  const id = useBusinessId();
  const owner = useRole() === 'owner';
  const path = '/businesses/' + id + '/sector';
  const query = useSectorProfile();
  const save = useMutation({
    mutationFn: async (sector: string) => {
      if (config.dataMode === 'live') await mutate(path, 'PATCH', { sector });
      else mockSectorProfiles.set(id, sector);
      await query.refetch();
    },
  });
  if (query.isPending) return <T>Loading business sector…</T>;
  if (query.isError) return <Button label="Retry business sector" onPress={() => void query.refetch()} />;
  return (
    <>
      <SectorPicker
        value={query.data.sector}
        disabled={!owner || save.isPending}
        onChange={(s) => save.mutate(s)}
      />
      {save.isError && <Banner tone="bad">Could not save the business sector.</Banner>}
      {save.isSuccess && <T>Business sector saved.</T>}
    </>
  );
}
