import { useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Card, Field, Heading, Pill, ProgressBar, QueryBoundary, Screen, StickyBar, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, useCreateOrder, useOverview, useRecords, useRole, type OrderDraft } from '@/lib/api/hooks';
import { ApiError, NetworkError, newIdempotencyKey } from '@/lib/api/client';
import { config } from '@/lib/config';
import { asciiDigits, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

function validDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return !isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

export default function NewOrder() {
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const isMock = config.dataMode === 'mock';
  const ov = useOverview(isMock);
  const create = useCreateOrder();
  const customersQuery = useRecords('customers');
  const customers: Record<string, string> = {};
  for (const it of customersQuery.data?.items ?? []) {
    const c = it as unknown as { id: string; customer: { name: string } };
    customers[c.id] = c.customer.name;
  }
  const previous = useRef<{ body: string; key: string } | null>(null);
  const [step, setStep] = useState(1);
  const [d, setD] = useState<OrderDraft>({ ref: '', customerId: null, orderValueTaka: '', paymentDays: '', costTaka: '', costDate: '', startDate: '', deliveryDate: '' });
  const set = (k: keyof OrderDraft) => (v: string) => setD((p) => ({ ...p, [k]: v }));
  const setNumber = (k: keyof OrderDraft) => (v: string) => set(k)(asciiDigits(v));

  const positiveTaka = (value: string) => {
    const clean = value.replace(/,/g, '');
    if (!/^\d+$/.test(clean)) return false;
    const significant = clean.replace(/^0+/, '');
    return significant.length >= 1 && significant.length <= 16;
  };
  const valid = step === 1
    ? !!d.ref.trim() && !!d.customerId && positiveTaka(d.orderValueTaka) && /^\d{1,3}$/.test(d.paymentDays) && validDate(d.startDate) && validDate(d.deliveryDate) && d.deliveryDate >= d.startDate
    : (!d.costTaka && !d.costDate) || (positiveTaka(d.costTaka) && validDate(d.costDate) && d.costDate >= d.startDate);

  const submit = () => {
    if (isMock && !ov.data) return;
    const payload = {
      ...d,
      ref: d.ref.trim(),
      ...(ov.data ? { reserveMinor: ov.data.reserve_floor_minor, openingMinor: ov.data.kpis.total_balance_minor } : {}),
    };
    const body = JSON.stringify(payload);
    if (previous.current?.body !== body) previous.current = { body, key: newIdempotencyKey() };
    create.mutate(
      { ...payload, key: previous.current.key },
      { onSuccess: (id) => router.replace({ pathname: '/deals/[id]', params: { id } }) },
    );
  };

  const bar = (
    <StickyBar>
      {step > 1 ? <Button variant="outline" label={t('back')} onPress={() => setStep(step - 1)} disabled={create.isPending} /> : null}
      {step < 3 ? (
        <Button label={t('next')} trailingIcon="chevron" disabled={!valid} onPress={() => setStep(step + 1)} />
      ) : (
        <Button label={t('draftSave')} busy={create.isPending} disabled={!canWrite(role) || (isMock && !ov.data)} onPress={submit} />
      )}
    </StickyBar>
  );

  const saveErrorMessage = create.error instanceof ApiError
    ? (create.error.status === 409 ? t('conflict') : create.error.message)
    : create.error instanceof NetworkError
      ? t('errorNetwork')
      : t('errorGeneric');

  return (
    <Screen title={t('newOrderCheck')} back bar={bar} right={<Pill tone="neutral">{`${t('step')} ${step}/3`}</Pill>} belowHeader={<ProgressBar step={step} of={3} />}>
      {!canWrite(role) ? <Banner tone="warn">{t('noPermission')}</Banner> : null}
      {step === 1 ? (
        <>
          <Heading title={t('orderQ')} subtitle={t('orderQSub')} />
          <Field label={t('orderCode')} value={d.ref} onChangeText={set('ref')} autoCapitalize="characters" maxLength={64} />
          <Field label={t('orderValue')} value={d.orderValueTaka} onChangeText={setNumber('orderValueTaka')} keyboardType="number-pad" suffix="৳" />
          <Field label={t('dateOrder')} value={d.startDate} onChangeText={setNumber('startDate')} placeholder="YYYY-MM-DD" />
          <Field label={t('deliveryDate')} value={d.deliveryDate} onChangeText={setNumber('deliveryDate')} placeholder="YYYY-MM-DD" />
          <T style={{ fontFamily: fonts.textBold }}>{t('buyer')}: {d.customerId ? customers[d.customerId] : t('noBuyer')}</T>
          <QueryBoundary q={customersQuery}>
            {() => (
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {Object.entries(customers).map(([id, name]) => <Button key={id} label={name} variant={id === d.customerId ? 'primary' : 'outline'} onPress={() => set('customerId')(id)} />)}
              </View>
            )}
          </QueryBoundary>
          <Field label={t('paymentDay')} value={d.paymentDays} onChangeText={setNumber('paymentDays')} keyboardType="number-pad" suffix={t('day')} />
          <T style={{ color: colors.muted, fontSize: 12 }}>{t('paymentAnchor')}</T>
        </>
      ) : null}
      {step === 2 ? (
        <>
          <Heading title={t('costQ')} subtitle={t('costQSub')} />
          <Field label={t('costAmount')} value={d.costTaka} onChangeText={setNumber('costTaka')} keyboardType="number-pad" suffix="৳" />
          <Field label={t('paymentDate')} value={d.costDate} onChangeText={setNumber('costDate')} placeholder="YYYY-MM-DD" />
        </>
      ) : null}
      {step === 3 ? (
        <>
          <Heading title={t('reserveQ')} subtitle={t('reserveQSub')} />
          {isMock ? (
            <QueryBoundary q={ov}>
              {(o) => (
                <Card style={{ padding: 0, overflow: 'hidden' }}>
                  <SummaryRow label={t('openingCash')} value={formatMoney(o.kpis.total_balance_minor, o.primary_currency)} />
                  <SummaryRow label={t('minReserve')} value={formatMoney(o.reserve_floor_minor, o.primary_currency)} hi last />
                </Card>
              )}
            </QueryBoundary>
          ) : (
            <Banner tone="soft">{t('reserveResolvedSeparately')}</Banner>
          )}
          <Card tone="tip">
            <T style={{ fontFamily: fonts.textBold }}>{t('whyReserve')}</T>
            <T style={{ color: colors.muted }}>{t('whyReserveSub')}</T>
          </Card>
          {create.isPending ? <Banner tone="soft">{t('computing')}</Banner> : null}
          {create.isError ? <Banner tone="bad">{saveErrorMessage}</Banner> : null}
        </>
      ) : null}
    </Screen>
  );
}
