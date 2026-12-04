import { useQuery } from '@tanstack/react-query';
import { config } from '@/lib/config';
import { mutate } from '@/lib/api/client';
import { useBusinessId } from '@/lib/api/hooks';
import type { PackagingEstimate, PackagingItem } from '@/lib/order-costing';
import { asciiDigits } from '@/lib/format';
import { useState } from 'react';
import { Button, Card, Field, Heading, T } from './ui';
import { ConsultButton } from './ConsultButton';
import { decimal, toMinor } from '@/lib/currency';
import { useSectorProfile } from '@/lib/api/business-sector';
import { sectors } from '@/lib/sectors';

type Props = {
  order: string;
  value: PackagingEstimate | null;
  onApply: (value: PackagingEstimate | null) => void;
};
export function Packaging(props: Props) {
  const profile = useSectorProfile();
  if (profile.isPending) return <T>Loading packaging items…</T>;
  if (!profile.data || !sectors[profile.data.sector])
    return <Button label="Retry packaging items" onPress={() => void profile.refetch()} />;
  const sector = sectors[profile.data.sector];
  return (
    <>
      <T>
        {sector.label} cost heads · {sector.costHeads.join(', ')}
      </T>
      <PackagingForm key={profile.data.sector} {...props} sector={profile.data.sector} />
    </>
  );
}
function PackagingForm({ order, value, onApply, sector }: Props & { sector: string }) {
  const [rows, setRows] = useState(() =>
    sectors[sector].packaging.map((p) => {
      const saved = value?.items.find((item) => item.name === p.name);
      return saved
        ? { name: p.name, price: decimal(saved.unit_minor), units: String(saved.units) }
        : { ...p, units: String(p.units) };
    }),
  );
  const [open, setOpen] = useState(false);
  function update(index: number, field: 'price' | 'units', value: string) {
    setRows((all) => all.map((row, i) => (i === index ? { ...row, [field]: value } : row)));
  }
  const valid = rows.every((r) => /^\d{1,8}$/.test(r.units) && toMinor(r.price) !== null);
  const business = useBusinessId();
  const items: PackagingItem[] = valid
    ? rows.map((r) => ({ name: r.name, units: Number(r.units), unit_minor: toMinor(r.price)! }))
    : [];
  const estimate = useQuery({
    queryKey: ['packaging-estimate', business, sector, items],
    enabled: open && valid,
    staleTime: Infinity,
    retry: false,
    queryFn: async () => {
      if (config.dataMode === 'live') {
        return mutate<{ amount_minor: string }>(
          '/businesses/' + business + '/sector/packaging-estimate',
          'POST',
          { items },
        );
      }
      const amount = items
        .reduce((sum, r) => sum + BigInt(r.units) * BigInt(r.unit_minor), BigInt(0))
        .toString();
      if (amount.length > 18) throw new Error('Estimate exceeds the supported amount.');
      return { amount_minor: amount };
    },
  });
  const result = valid ? estimate.data : undefined;
  const total = result && decimal(result.amount_minor);
  if (!open)
    return (
      <>
        {value && <T>Included packaging · BDT {decimal(value.amount_minor)}</T>}
        <Button
          variant="outline"
          label={(value ? 'Edit ' : 'Estimate ') + sectors[sector].label.toLowerCase() + ' packaging'}
          onPress={() => setOpen(true)}
        />
        {value && <Button variant="outline" label="Remove packaging" onPress={() => onApply(null)} />}
      </>
    );
  return (
    <Card>
      <Heading
        title={sectors[sector].label + ' packaging'}
        subtitle="Example quantities for 100 garments. Edit quantities and BDT unit prices."
      />
      {rows.map((r, i) => (
        <Card key={r.name}>
          <T>{r.name}</T>
          <Field
            label="Quantity"
            value={r.units}
            onChangeText={(v) => update(i, 'units', asciiDigits(v))}
            keyboardType="number-pad"
          />
          <Field
            label="Unit price (BDT)"
            value={r.price}
            onChangeText={(v) => update(i, 'price', asciiDigits(v))}
            keyboardType="decimal-pad"
          />
        </Card>
      ))}
      {total && result ? (
        <>
          <T>Packaging estimate · BDT {total}</T>
          <ConsultButton
            snapshot={[
              'Packaging estimate · ' + order,
              ...rows.map((r) => r.name + ' · ' + r.units + ' × BDT ' + r.price),
              'Budget BDT ' + total + ' for packaging.',
            ].join('\n')}
          />
          <Button
            disabled={result.amount_minor === '0'}
            label="Include packaging in supplier total"
            onPress={() => {
              onApply({ items, amount_minor: result.amount_minor });
              setOpen(false);
            }}
          />
        </>
      ) : !valid ? (
        <T>Enter valid quantities and prices.</T>
      ) : estimate.isError ? (
        <Button
          variant="outline"
          label="Estimate unavailable · retry"
          onPress={() => void estimate.refetch()}
        />
      ) : (
        <T>Calculating estimate…</T>
      )}
      <Button label="Close estimate" variant="outline" onPress={() => setOpen(false)} />
    </Card>
  );
}
