import { useState } from 'react';
import { Button, Card, Field, Screen, T } from '@/components/ui';
import { CurrencyPicker, RateInfo } from '@/components/CurrencyFields';
import { converter, type Currency } from '@/lib/currency';
import { useRates } from '@/lib/use-rates';
import { asciiDigits } from '@/lib/format';

export default function CurrencyConverter() {
  const [amount, setAmount] = useState('');
  const [from, setFrom] = useState<Currency>('BDT');
  const [to, setTo] = useState<Currency>('USD');
  const query = useRates();
  const result = converter(query.data)(amount, from, to);
  return (
    <Screen title="Currency converter" back>
      <Field
        label="Amount"
        value={amount}
        onChangeText={(v) => setAmount(asciiDigits(v))}
        keyboardType="decimal-pad"
      />
      <CurrencyPicker label="From" value={from} onChange={setFrom} />
      <Button
        label="Swap currencies"
        variant="outline"
        onPress={() => {
          setFrom(to);
          setTo(from);
        }}
      />
      <CurrencyPicker label="To" value={to} onChange={setTo} />
      <Card>
        <T>
          {result !== null
            ? result + ' ' + to
            : amount && query.data
              ? 'Enter a valid amount with up to two decimals.'
              : 'Enter an amount to convert.'}
        </T>
        <RateInfo query={query} from={from} to={to} />
      </Card>
    </Screen>
  );
}
