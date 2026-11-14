import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, View } from 'react-native';

import { Icon } from '@/components/Icon';
import { Banner, Button, Card, Field, OtpRow, Screen, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useRequestLinkOtp, useSubscription, useVerifyLinkOtp } from '@/lib/api/hooks';
import { usePrefs, type StringKey } from '@/lib/i18n';
import { frequencyKey } from '@/lib/status';

export default function LinkNumber() {
  const { t, colors } = usePrefs();
  const router = useRouter();
  const sub = useSubscription();
  const req = useRequestLinkOtp();
  const ver = useVerifyLinkOtp();
  const [msisdn, setMsisdn] = useState('');
  const [consent, setConsent] = useState(false);
  const [otp, setOtp] = useState('');
  const plan = sub.data?.plan;
  const amount = plan ? (plan.amount_bdt === 'TBD' ? t('priceTbd') : `৳${plan.amount_bdt}`) : '—';
  const consentText = `${t('consentText')}: ${plan?.name ?? ''} / ${amount} / ${plan?.frequency ?? ''}`;
  const attempt = req.data?.attempt_id;

  return (
    <Screen title={t('linkTitle')} back>
      <T style={{ color: colors.muted }}>{t('linkSub')}</T>
      {!attempt ? (
        <>
          <Field label={t('phone')} value={msisdn} onChangeText={setMsisdn} keyboardType="phone-pad" autoComplete="tel" placeholder="01XXXXXXXXX" />
          <Card tone="soft" style={{ padding: 0, overflow: 'hidden', borderRadius: 14 }}>
            <T style={{ padding: 14, paddingBottom: 6, fontFamily: fonts.textBold }}>{t('consentTitle')}</T>
            <SummaryRow label={t('planName')} value={plan?.name ?? '—'} />
            <SummaryRow label={t('planAmount')} value={amount} />
            <SummaryRow label={t('planFrequency')} value={plan ? (frequencyKey(plan.frequency) ? t(frequencyKey(plan.frequency) as StringKey) : plan.frequency) : '—'} last />
          </Card>
          <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: consent }} onPress={() => setConsent(!consent)} style={{ minHeight: 48, flexDirection: 'row', gap: 10, alignItems: 'center' }}>
            <View style={{ width: 24, height: 24, borderRadius: 7, borderWidth: 1.5, borderColor: colors.teal, backgroundColor: consent ? colors.teal : 'transparent', alignItems: 'center', justifyContent: 'center' }}>
              {consent ? <Icon name="check" size={16} color={colors.onTeal} /> : null}
            </View>
            <T style={{ flex: 1, fontSize: 13 }}>{t('consentText')}</T>
          </Pressable>
          {req.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
          <Button label={t('getOtp')} busy={req.isPending} disabled={!consent || msisdn.replace(/\D/g, '').length < 10 || !plan} onPress={() => req.mutate({ msisdn: msisdn.replace(/\s/g, ''), consent: consentText })} />
        </>
      ) : (
        <>
          <Banner tone="good">{t('otpSent')}</Banner>
          <T style={{ fontFamily: fonts.textBold }}>{t('enterOtp')}</T>
          <OtpRow value={otp} onChange={setOtp} />
          {ver.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
          <Button label={t('confirmOtp')} busy={ver.isPending} disabled={otp.length < 6} onPress={() => ver.mutate({ attemptId: attempt, otp }, { onSuccess: () => router.replace('/plan') })} />
        </>
      )}
    </Screen>
  );
}
