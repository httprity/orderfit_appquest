import { useRouter } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { emptyOrderTerms, OrderTermsFields, orderTermsPayload, validDate } from '@/components/OrderTermsFields';
import { AddBuyer } from '@/components/AddBuyer';
import { Banner, Button, Card, Field, Heading, Pill, ProgressBar, QueryBoundary, Screen, StickyBar, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, useCreateOrder, useCustomers, useOverview, useRole } from '@/lib/api/hooks';
import { ApiError, NetworkError } from '@/lib/api/client';
import { config } from '@/lib/config';
import { asciiDigits, formatMoney } from '@/lib/format';
import { usePrefs, type StringKey } from '@/lib/i18n';

type OrderDraft = { ref: string; customerId: string | null; orderValueTaka: string; paymentDays: string; costTaka: string; costDate: string; startDate: string; deliveryDate: string };

function positiveTakaToMinor(value: string): string | null {
  if (!/^(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?$/.test(value)) return null;
  const [whole, fraction = ''] = value.replace(/,/g, '').split('.');
  const minor = (whole + fraction.padEnd(2, '0')).replace(/^0+/, '');
  return minor.length >= 1 && minor.length <= 18 ? minor : null;
}

export default function NewOrder() {
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const isMock = config.dataMode === 'mock';
  const ov = useOverview(isMock);
  const create = useCreateOrder();
  const customersQuery = useCustomers();
  const [step, setStep] = useState(1);
  const [addingBuyer, setAddingBuyer] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [terms, setTerms] = useState(emptyOrderTerms);
  const [d, setD] = useState<OrderDraft>({ ref: '', customerId: null, orderValueTaka: '', paymentDays: '', costTaka: '', costDate: '', startDate: '', deliveryDate: '' });
  const set = (k: keyof OrderDraft) => (v: string) => setD((p) => ({ ...p, [k]: v }));
  const setNumber = (k: keyof OrderDraft) => (v: string) => set(k)(asciiDigits(v));

  const reference = d.ref.trim();
  const customer = customersQuery.data?.items.find(({ id }) => id === d.customerId);
  const orderMinor = positiveTakaToMinor(d.orderValueTaka);
  const costMinor = positiveTakaToMinor(d.costTaka);
  const paymentDays = Number(d.paymentDays);
  const validPaymentDays = /^\d{1,3}$/.test(d.paymentDays);
  const validOrderDate = validDate(d.startDate);
  const paymentDateOutOfRange = validOrderDate && validPaymentDays &&
    Date.parse(d.startDate) + paymentDays * 86_400_000 > Date.parse('9999-12-31');
  function detailIssue(): StringKey | undefined {
    if (!reference || /[\u0000-\u001f\u007f]/.test(reference)) return 'needOrderCode';
    if (!orderMinor) return 'needOrderValue';
    if (!validOrderDate) return 'needOrderDate';
    if (!validDate(d.deliveryDate) || d.deliveryDate < d.startDate) return 'needDeliveryDate';
    if (!customer) return 'needBuyer';
    if (!isMock) return;
    if (!validPaymentDays) return 'needPaymentDays';
    if (paymentDateOutOfRange) return 'paymentDateRange';
  }
  function supplierCostIssue(): StringKey | undefined {
    if (!d.costTaka && !d.costDate) return;
    if (!costMinor) return 'needCostAmount';
    if (!validDate(d.costDate) || d.costDate < d.startDate) return 'needCostDate';
  }
  const detailsIssue = detailIssue();
  const explicit = orderTermsPayload(terms, d.startDate);
  const costIssue = isMock ? supplierCostIssue() : explicit ? undefined : 'needCostDate';
  const issue = step === 1 ? detailsIssue : costIssue;
  const canSave = !detailsIssue && !costIssue && canWrite(role) && (!isMock || !!ov.data);
  const goToStep = (next: number) => {
    setAttempted(false);
    setStep(next);
  };

  const submit = () => {
    if (!canSave || create.isPending || !customer || !orderMinor || (!isMock && !explicit)) return;
    create.mutate(
      {
        body: {
          public_ref: reference,
          customer_id: customer.id,
          order_date: d.startDate,
          delivery_date: d.deliveryDate,
          order_value_minor: orderMinor,
          ...(isMock ? {
            payment_days: paymentDays,
            supplier_cost: costMinor ? { amount_minor: costMinor, event_date: d.costDate } : null,
          } : explicit),
        },
        mockCash: isMock && ov.data
          ? { reserveMinor: ov.data.reserve_floor_minor, openingMinor: ov.data.kpis.total_balance_minor }
          : undefined,
      },
      { onSuccess: (id) => router.replace({ pathname: '/deals/[id]', params: { id } }) },
    );
  };

  if (!canWrite(role)) {
    return <Screen title={t('newOrderCheck')} back><Banner tone="warn">{t('noPermission')}</Banner></Screen>;
  }

  const bar = (
    <StickyBar>
      {attempted && issue ? <Banner tone="bad">{t(issue)}</Banner> : null}
      {step < 3 ? (
        <Button label={t(step === 1 ? 'enterCosts' : isMock ? 'reviewReserve' : 'next')} trailingIcon="chevron" disabled={step === 1 && addingBuyer} onPress={() => issue ? setAttempted(true) : goToStep(step + 1)} />
      ) : (
        <Button label={t('draftSave')} busy={create.isPending} disabled={!canSave} onPress={submit} />
      )}
    </StickyBar>
  );

  const saveErrorMessage = create.error instanceof ApiError
    ? (create.error.status === 409 ? t('draftConflict') : create.error.message)
    : create.error instanceof NetworkError
      ? t('errorNetwork')
      : t('errorGeneric');

  return (
    <Screen key={step} title={t('newOrderCheck')} back={step === 1 ? true : () => { if (!create.isPending) goToStep(step - 1); }} bar={bar} right={<Pill tone="neutral">{`${t('step')} ${step}/3`}</Pill>} belowHeader={<ProgressBar step={step} of={3} />}>
      {step === 1 ? (
        <>
          <Heading title={t('orderQ')} subtitle={t('orderQSub')} />
          <Field label={t('orderCode')} value={d.ref} onChangeText={set('ref')} autoCapitalize="characters" maxLength={64} />
          <Field label={t('orderValue')} value={d.orderValueTaka} onChangeText={setNumber('orderValueTaka')} keyboardType="decimal-pad" suffix="৳" />
          <Field label={t('dateOrder')} value={d.startDate} onChangeText={setNumber('startDate')} placeholder="YYYY-MM-DD" />
          <Field label={t('deliveryDate')} value={d.deliveryDate} onChangeText={setNumber('deliveryDate')} placeholder="YYYY-MM-DD" />
          <T style={{ fontFamily: fonts.textBold }}>{t('buyer')}: {customer?.name ?? t('noBuyer')}</T>
          <QueryBoundary q={customersQuery}>
            {({ items }) => items.length === 0 ? <Banner tone="soft">{t('emptyCustomers')}</Banner> : (
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {items.map(({ id, name }) => <Button key={id} label={name} variant={id === d.customerId ? 'primary' : 'outline'} onPress={() => set('customerId')(id)} />)}
              </View>
            )}
          </QueryBoundary>
          {canWrite(role) ? (
            <AddBuyer open={addingBuyer} setOpen={setAddingBuyer} onCreated={set('customerId')} />
          ) : null}
          {isMock ? (
            <>
              <Field label={t('paymentDay')} value={d.paymentDays} onChangeText={setNumber('paymentDays')} keyboardType="number-pad" suffix={t('day')} />
              <T style={{ color: colors.muted, fontSize: 12 }}>{t('paymentAnchor')}</T>
              {paymentDateOutOfRange ? <Banner tone="warn">{t('paymentDateRange')}</Banner> : null}
            </>
          ) : <OrderTermsFields section="payments" value={terms} onChange={setTerms} />}
        </>
      ) : null}
      {step === 2 ? (
        <>
          <Heading title={t('costQ')} subtitle={t('costQSub')} />
          {isMock ? (
            <>
              <Field label={t('costAmount')} value={d.costTaka} onChangeText={setNumber('costTaka')} keyboardType="decimal-pad" suffix="৳" />
              <Field label={t('paymentDate')} value={d.costDate} onChangeText={setNumber('costDate')} placeholder="YYYY-MM-DD" />
            </>
          ) : <OrderTermsFields section="costs" value={terms} onChange={setTerms} />}
        </>
      ) : null}
      {step === 3 ? (
        <>
          {isMock ? (
            <>
              <Heading title={t('reserveQ')} subtitle={t('reserveQSub')} />
              <QueryBoundary q={ov}>
                {(o) => (
                  <Card style={{ padding: 0, overflow: 'hidden' }}>
                    <SummaryRow label={t('openingCash')} value={formatMoney(o.kpis.total_balance_minor, o.primary_currency)} />
                    <SummaryRow label={t('minReserve')} value={formatMoney(o.reserve_floor_minor, o.primary_currency)} hi last />
                  </Card>
                )}
              </QueryBoundary>
              <Card tone="tip">
                <T style={{ fontFamily: fonts.textBold }}>{t('whyReserve')}</T>
                <T style={{ color: colors.muted }}>{t('whyReserveSub')}</T>
              </Card>
            </>
          ) : (
            <Banner tone="soft">{t('reserveResolvedSeparately')}</Banner>
          )}
          {create.isError ? <Banner tone="bad">{saveErrorMessage}</Banner> : null}
        </>
      ) : null}
    </Screen>
  );
}
