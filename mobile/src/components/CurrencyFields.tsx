import { Linking, View } from 'react-native';
import { Banner, Button, T } from './ui';
import { currencies, type Currency } from '@/lib/currency';
import type { useRates } from '@/lib/use-rates';

export function CurrencyPicker({
  label,
  value,
  onChange,
}: {
  label: string;
  value: Currency;
  onChange: (c: Currency) => void;
}) {
  return (
    <View style={{ gap: 6 }}>
      <T>{label}</T>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
        {currencies.map((c) => (
          <Button
            key={c}
            label={c}
            variant={value === c ? 'primary' : 'outline'}
            onPress={() => onChange(c)}
          />
        ))}
      </View>
    </View>
  );
}

export function RateInfo({
  query,
  from,
  to,
}: {
  query: ReturnType<typeof useRates>;
  from: Currency;
  to: Currency;
}) {
  const table = query.data;
  if (!table)
    return query.isPending ? (
      <T>Loading exchange rates…</T>
    ) : (
      <>
        <Banner tone="warn">{query.error?.message ?? 'Exchange rates unavailable.'}</Banner>
        <Button label="Retry rates" onPress={() => void query.refetch()} />
      </>
    );
  return (
    <View style={{ gap: 4 }}>
      <T>
        1 {from} = {Number((table.rates[to] / table.rates[from]).toPrecision(8))} {to}
      </T>
      <T>Last updated {new Date(table.updated * 1000).toLocaleString()}</T>
      {table.cached && <Banner tone="warn">Cached rates may be outdated.</Banner>}
      <T onPress={() => void Linking.openURL('https://www.exchangerate-api.com')}>
        Rates by Exchange Rate API ↗
      </T>
    </View>
  );
}
