import { useRouter } from 'expo-router';
import { View } from 'react-native';

import { Banner, Button, Card, IconTile, Pill, QueryBoundary, Screen, SummaryRow, T } from '@/components/ui';
import { useSubscription, useUnsubscribe, useRole } from '@/lib/api/hooks';
import type { SubscriptionState } from '@/lib/api/applink';
import { config } from '@/lib/config';
import { fonts } from '@/constants/theme';
import { usePrefs } from '@/lib/i18n';
import { frequencyKey, subStateKey } from '@/lib/status';

const tone = (s: SubscriptionState) => (s === 'REGISTERED' || s === 'TRIAL' ? 'good' : s === 'TEMPORARY_BLOCKED' ? 'bad' : 'neutral') as 'good' | 'bad' | 'neutral';

export default function Plan() {
  const { t } = usePrefs();
  const router = useRouter();
  const q = useSubscription();
  const unsub = useUnsubscribe();
  const role = useRole();
  const authorized = role === 'owner';
  const freqText = (f: string) => {
    const k = frequencyKey(f);
    return k ? t(k) : f;
  };
  return (
    <Screen title={t('yourPlan')} back>
      {config.dataMode === 'mock' ? <Banner tone="soft">{t('telcoAlerts')}</Banner> : null}
      {q.data && !q.data.sms_available ? <Banner tone="soft">{t('smsUnavailable')}</Banner> : null}
      <QueryBoundary q={q}>
        {(s) => {
          const linked = s.state === 'REGISTERED' || s.state === 'TRIAL';
          const canCancel = s.cancel_available;
          const canLink = (s.signup_available || config.dataMode === 'mock') &&
            ['NOT_LINKED', 'UNREGISTERED', 'INITIAL'].includes(s.state);
          return (
            <>
              <Card style={{ gap: 10 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                  <IconTile name="phone" size={42} />
                  <View style={{ flex: 1, gap: 4 }}>
                    <T style={{ fontFamily: fonts.textBold, fontSize: 18 }}>{s.plan.name}</T>
                    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                      <Pill tone={tone(s.state)}>{t(subStateKey(s.state))}</Pill>
                      {config.dataMode === 'mock' ? <Pill tone="neutral">{t('sandboxBadge')}</Pill> : null}
                    </View>
                  </View>
                </View>
                <SummaryRow label={t('phone')} value={s.msisdn_display ?? '—'} />
                <SummaryRow label={t('planAmount')} value={s.plan.amount_bdt === 'TBD' ? t('priceTbd') : `৳${s.plan.amount_bdt}`} />
                <SummaryRow label={t('planFrequency')} value={freqText(s.plan.frequency)} last />
              </Card>
              {!authorized ? <Banner tone="soft">{t('readOnly')}</Banner> : null}
              {s.state === 'REG_PENDING' ? <Banner tone="soft">{t('activationPending')}</Banner> : null}
              {s.state === 'CANCEL_PENDING' ? <Banner tone="soft">{t('cancellationPending')}</Banner> : null}
              {authorized && linked && config.dataMode === 'mock' ? (
                <Button variant="outline" label={t('payTitle')} onPress={() => router.push('/plan/pay')} />
              ) : null}
              {authorized && canCancel ? (
                <Button variant="outline" tone="danger" label={t('unsubscribe')} busy={unsub.isPending} onPress={() => unsub.mutate()} />
              ) : null}
              {authorized && canLink ? (
                <Button label={t(s.state === 'UNREGISTERED' ? 'replaceBillingNumber' : 'linkNumber')} trailingIcon="phone" onPress={() => router.push('/plan/link-number')} />
              ) : null}
              {authorized && !canCancel && !canLink && ['INITIAL', 'NOT_LINKED', 'UNREGISTERED'].includes(s.state) ? (
                <Banner tone="soft">{t(s.state === 'INITIAL' ? 'signupInProgress' : 'paymentUnavailable')}</Banner>
              ) : null}
              {unsub.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
            </>
          );
        }}
      </QueryBoundary>
    </Screen>
  );
}
