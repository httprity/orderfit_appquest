import { useRouter } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Card, Eyebrow, Field, ProgressBar, QueryBoundary, Screen, StickyBar, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, useCreateOrder, useOverview, useRole, type OrderDraft } from '@/lib/api/hooks';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

/** Calendar date arithmetic only (no money): today + n days as YYYY-MM-DD. */
const isoPlus = (n: number) => {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() + (Number.isFinite(n) ? n : 0));
  return d.toISOString().slice(0, 10);
};

export default function NewOrder() {
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const ov = useOverview();
  const create = useCreateOrder();
  const [step, setStep] = useState(1);
  const [d, setD] = useState<OrderDraft>({ ref: '', customerId: null, orderValueTaka: '', paymentDays: '', costTaka: '', costDay: '', orderDay: '0' });
  const set = (k: keyof OrderDraft) => (v: string) => setD((p) => ({ ...p, [k]: v }));

  const valid = step === 1 ? d.ref.trim().length > 0 && d.orderValueTaka.replace(/\D/g, '').length > 0 && d.paymentDays.length > 0 : true;

  const submit = () => {
    const o = ov.data;
    if (!o) return;
    create.mutate(
      { ...d, startDate: isoPlus(0), costDate: isoPlus(Number(d.costDay) || 0), reserveMinor: o.reserve_floor_minor, openingMinor: o.kpis.total_balance_minor },
      { onSuccess: (id) => router.replace({ pathname: '/deals/[id]', params: { id } }) },
    );
  };

  const bar = (
    <StickyBar>
      {step > 1 ? <Button variant="outline" label={t('back')} onPress={() => setStep(step - 1)} disabled={create.isPending} /> : null}
      {step < 3 ? (
        <Button label={t('next')} trailingIcon="chevron" disabled={!valid} onPress={() => setStep(step + 1)} />
      ) : (
        <Button label={t('checkCash')} busy={create.isPending} disabled={!canWrite(role) || !ov.data} onPress={submit} />
      )}
    </StickyBar>
  );

  return (
    <Screen title={t('newOrderCheck')} back bar={bar}>
      <View style={{ gap: 6 }}>
        <Eyebrow>{`${t('step')} ${step}/3`}</Eyebrow>
        <ProgressBar step={step} of={3} />
      </View>
      {!canWrite(role) ? <Banner tone="warn">{t('noPermission')}</Banner> : null}
      {step === 1 ? (
        <>
          <T style={{ fontFamily: fonts.textBold, fontSize: 22 }}>{t('orderQ')}</T>
          <T style={{ color: colors.muted }}>{t('orderQSub')}</T>
          <Field label={t('orderCode')} value={d.ref} onChangeText={set('ref')} autoCapitalize="characters" />
          <Field label={t('orderValue')} value={d.orderValueTaka} onChangeText={set('orderValueTaka')} keyboardType="number-pad" suffix="৳" />
          <Field label={t('paymentDay')} value={d.paymentDays} onChangeText={set('paymentDays')} keyboardType="number-pad" suffix={t('day')} />
        </>
      ) : null}
      {step === 2 ? (
        <>
          <T style={{ fontFamily: fonts.textBold, fontSize: 22 }}>{t('costQ')}</T>
          <T style={{ color: colors.muted }}>{t('costQSub')}</T>
          <Field label={t('costAmount')} value={d.costTaka} onChangeText={set('costTaka')} keyboardType="number-pad" suffix="৳" />
          <Field label={t('costDay')} value={d.costDay} onChangeText={set('costDay')} keyboardType="number-pad" suffix={t('day')} />
        </>
      ) : null}
      {step === 3 ? (
        <>
          <T style={{ fontFamily: fonts.textBold, fontSize: 22 }}>{t('reserveQ')}</T>
          <T style={{ color: colors.muted }}>{t('reserveQSub')}</T>
          <QueryBoundary q={ov}>
            {(o) => (
              <Card style={{ padding: 0, overflow: 'hidden' }}>
                <SummaryRow label={t('openingCash')} value={formatMoney(o.kpis.total_balance_minor)} />
                <SummaryRow label={t('minReserve')} value={formatMoney(o.reserve_floor_minor)} hi last />
              </Card>
            )}
          </QueryBoundary>
          <Card tone="tip">
            <T style={{ fontFamily: fonts.textBold }}>{t('whyReserve')}</T>
            <T style={{ color: colors.muted }}>{t('whyReserveSub')}</T>
          </Card>
          {create.isPending ? <Banner tone="soft">{t('computing')}</Banner> : null}
          {create.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
        </>
      ) : null}
    </Screen>
  );
}
