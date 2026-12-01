import { useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Card, CheckboxCard, ErrorView, Field, Heading, IconTile, Loading, Pill, Screen, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { isFeatureAvailable } from '@/lib/api/availability';
import { newIdempotencyKey } from '@/lib/api/client';
import { canApprove, hasDisclosedPrice, useRequestLinkOtp, useRole, useSubscription, useVerifyLinkOtp } from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { asciiDigits } from '@/lib/format';
import { usePrefs, type StringKey } from '@/lib/i18n';
import { frequencyKey } from '@/lib/status';

export default function LinkNumber() {
  const { t } = usePrefs();
  if (!isFeatureAvailable('applinkPlan', config.dataMode)) {
    return (
      <Screen title={t('linkTitle')} back>
        <Banner tone="soft">{t('planUnavailable')}</Banner>
      </Screen>
    );
  }
  return <MockLinkNumber />;
}

function MockLinkNumber() {
  const { t } = usePrefs();
  const router = useRouter();
  const sub = useSubscription();
  const role = useRole();
  const req = useRequestLinkOtp();
  const ver = useVerifyLinkOtp();
  const [msisdn, setMsisdn] = useState('');
  const [acceptedTerms, setAcceptedTerms] = useState<string | null>(null);
  const attemptKey = useRef<{ terms: string; key: string } | null>(null);
  const [otp, setOtp] = useState('');
  const plan = sub.data?.plan;
  const amount = plan ? (plan.amount_bdt === 'TBD' ? t('priceTbd') : `৳${plan.amount_bdt}`) : '—';
  const consentText = `${t('consentText')}: ${plan?.name ?? ''} / ${amount} / ${plan?.frequency ?? ''}`;
  const consent = acceptedTerms === consentText;
  const attempt = req.data?.attempt_id;
  const phone = msisdn.replace(/\s/g, '');
  const priced = hasDisclosedPrice(plan?.amount_bdt);
  if (!canApprove(role)) return <Screen title={t('linkTitle')} back><Banner tone="soft">{t('readOnly')}</Banner></Screen>;

  if (!attempt && !priced) {
    return (
      <Screen title={t('linkTitle')} back>
        {sub.isLoading ? <Loading /> : sub.isError ? <ErrorView error={sub.error} onRetry={() => void sub.refetch()} />
          : <Banner tone="soft">{t('paymentUnavailable')}</Banner>}
      </Screen>
    );
  }

  return (
    <Screen title={t('linkTitle')} back>
      <View style={{ alignItems: 'center', gap: 8 }}>
        <IconTile name="phone" size={52} />
        <Heading title={t('linkNumber')} subtitle={t('linkSub')} centered />
        <Pill tone="neutral">{t('sandboxBadge')}</Pill>
      </View>
      {!attempt ? (
        <>
          <Field label={t('phone')} value={msisdn} onChangeText={(value) => setMsisdn(asciiDigits(value))} keyboardType="phone-pad" autoComplete="tel" placeholder="01XXXXXXXXX" />
          <Card tone="soft" style={{ padding: 0, overflow: 'hidden', borderRadius: 14 }}>
            <T style={{ padding: 14, paddingBottom: 6, fontFamily: fonts.textBold }}>{t('consentTitle')}</T>
            <SummaryRow label={t('planName')} value={plan?.name ?? '—'} />
            <SummaryRow label={t('planAmount')} value={amount} />
            <SummaryRow label={t('planFrequency')} value={plan ? (frequencyKey(plan.frequency) ? t(frequencyKey(plan.frequency) as StringKey) : plan.frequency) : '—'} last />
          </Card>
          <CheckboxCard checked={consent} onPress={() => setAcceptedTerms(consent ? null : consentText)} title={t('consentText')} />
          {req.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
          <Button label={t('getOtp')} busy={req.isPending} disabled={!consent || !/^(?:\+?880|0)1\d{9}$/.test(phone) || !priced} onPress={() => {
            const terms = JSON.stringify([phone, consentText]);
            if (attemptKey.current?.terms !== terms) attemptKey.current = { terms, key: newIdempotencyKey() };
            req.mutate({ msisdn: phone, consent: consentText, key: attemptKey.current.key });
          }} />
        </>
      ) : (
        <>
          <Banner tone="good">{t('otpSent')}</Banner>
          <Field label={t('enterOtp')} value={otp} keyboardType="number-pad" autoComplete="one-time-code"
            onChangeText={(value) => setOtp(asciiDigits(value).replace(/[^0-9]/g, '').slice(0, 6))} />
          {ver.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
          <Button label={t('confirmOtp')} busy={ver.isPending} disabled={otp.length < 6} onPress={() => ver.mutate({ attemptId: attempt, otp }, { onSuccess: () => router.replace('/plan') })} />
        </>
      )}
    </Screen>
  );
}
