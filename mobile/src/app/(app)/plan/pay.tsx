import { useState } from 'react';
import { View } from 'react-native';

import { Icon } from '@/components/Icon';
import { Banner, Button, Card, OtpRow, Screen, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useConfirmCharge, useStartCharge, useSubscription } from '@/lib/api/hooks';
import type { ChargeView } from '@/lib/api/applink';
import { usePrefs, type StringKey } from '@/lib/i18n';
import { frequencyKey } from '@/lib/status';

export default function Pay() {
  const { t, colors } = usePrefs();
  const sub = useSubscription();
  const start = useStartCharge();
  const confirm = useConfirmCharge();
  const [otp, setOtp] = useState('');
  const charge: ChargeView | undefined = confirm.data ?? start.data;
  const plan = sub.data?.plan;
  const amount = plan ? (plan.amount_bdt === 'TBD' ? t('priceTbd') : `৳${plan.amount_bdt}`) : '—';

  // "Paid" is shown only when the backend reports PAID.
  const outcome = charge?.state;
  return (
    <Screen title={t('payTitle')} back>
      <T style={{ color: colors.muted }}>{t('paySub')}</T>
      <Card style={{ padding: 0, overflow: 'hidden' }}>
        <SummaryRow label={t('planName')} value={plan?.name ?? '—'} />
        <SummaryRow label={t('planAmount')} value={amount} />
        <SummaryRow label={t('planFrequency')} value={plan ? (frequencyKey(plan.frequency) ? t(frequencyKey(plan.frequency) as StringKey) : plan.frequency) : '—'} last />
      </Card>
      {outcome === 'PAID' ? (
        <View style={{ alignItems: 'center', gap: 10, paddingVertical: 20 }}>
          <View style={{ width: 56, height: 56, borderRadius: 28, backgroundColor: colors.greenSoft, alignItems: 'center', justifyContent: 'center' }}>
            <Icon name="check" color={colors.green} size={28} />
          </View>
          <T style={{ fontFamily: fonts.textBold, fontSize: 18 }}>{t('paid')}</T>
        </View>
      ) : (
        <>
          {outcome === 'FAILED' ? <Banner tone="bad">{t('payFailed')}</Banner> : null}
          {outcome === 'UNKNOWN' || outcome === 'SUBMITTED' ? <Banner tone="warn">{outcome === 'UNKNOWN' ? t('payUnknown') : t('payPending')}</Banner> : null}
          {start.isError || confirm.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
          {outcome === 'PENDING_OTP' || outcome === 'FAILED' ? (
            <>
              <T style={{ fontFamily: fonts.textBold }}>{t('enterOtp')}</T>
              <OtpRow value={otp} onChange={setOtp} />
              <Button label={t('payConfirm')} busy={confirm.isPending} disabled={otp.length < 6} onPress={() => confirm.mutate({ chargeId: charge!.charge_id, otp })} />
            </>
          ) : (
            <Button label={t('payStart')} busy={start.isPending} disabled={!plan} onPress={() => start.mutate()} />
          )}
        </>
      )}
    </Screen>
  );
}
