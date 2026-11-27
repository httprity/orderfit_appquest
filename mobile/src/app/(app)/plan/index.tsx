import { useRouter } from 'expo-router';
import { View } from 'react-native';

import { Banner, Button, Card, IconTile, Pill, QueryBoundary, Screen, SummaryRow, T } from '@/components/ui';
import { isFeatureAvailable } from '@/lib/api/availability';
import { useSubscription, useUnsubscribe, useRole, canApprove, hasDisclosedPrice } from '@/lib/api/hooks';
import type { SubscriptionState } from '@/lib/api/applink';
import { config } from '@/lib/config';
import { fonts } from '@/constants/theme';
import { usePrefs } from '@/lib/i18n';
import { frequencyKey, subStateKey } from '@/lib/status';

const tone = (s: SubscriptionState) => (s === 'REGISTERED' || s === 'TRIAL' ? 'good' : s === 'TEMPORARY_BLOCKED' ? 'bad' : 'neutral') as 'good' | 'bad' | 'neutral';

export default function Plan() {
  const { t } = usePrefs();
  if (!isFeatureAvailable('applinkPlan', config.dataMode)) {
    return (
      <Screen title={t('yourPlan')} back>
        <Banner tone="soft">{t('planUnavailable')}</Banner>
      </Screen>
    );
  }
  return <MockPlan />;
}

function MockPlan() {
  const { t } = usePrefs();
  const router = useRouter();
  const q = useSubscription();
  const unsub = useUnsubscribe();
  const role = useRole();
  const authorized = canApprove(role);
  const freqText = (f: string) => {
    const k = frequencyKey(f);
    return k ? t(k) : f;
  };
  return (
    <Screen title={t('yourPlan')} back>
      <Banner tone="soft">{t('telcoAlerts')}</Banner>
      <QueryBoundary q={q}>
        {(s) => {
          const linked = s.state === 'REGISTERED' || s.state === 'TRIAL';
          return (
            <>
              <Card style={{ gap: 10 }}>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                  <IconTile name="phone" size={42} />
                  <View style={{ flex: 1, gap: 4 }}>
                    <T style={{ fontFamily: fonts.textBold, fontSize: 18 }}>{s.plan.name}</T>
                    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                      <Pill tone={tone(s.state)}>{t(subStateKey(s.state))}</Pill>
                      <Pill tone="neutral">{t('sandboxBadge')}</Pill>
                    </View>
                  </View>
                </View>
                <SummaryRow label={t('phone')} value={s.msisdn_display ?? '—'} />
                <SummaryRow label={t('planAmount')} value={s.plan.amount_bdt === 'TBD' ? t('priceTbd') : `৳${s.plan.amount_bdt}`} />
                <SummaryRow label={t('planFrequency')} value={freqText(s.plan.frequency)} last />
              </Card>
              {!authorized ? <Banner tone="soft">{t('readOnly')}</Banner> : null}
              {authorized && linked ? (
                <>
                  <Banner tone="soft">{t('oneOffUnavailable')}</Banner>
                  <Button variant="outline" tone="danger" label={t('unsubscribe')} busy={unsub.isPending} onPress={() => unsub.mutate()} />
                </>
              ) : authorized && !hasDisclosedPrice(s.plan.amount_bdt) ? (
                <Banner tone="soft">{t('paymentUnavailable')}</Banner>
              ) : authorized ? (
                <Button label={t('linkNumber')} trailingIcon="phone" onPress={() => router.push('/plan/link-number')} />
              ) : null}
              {unsub.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
            </>
          );
        }}
      </QueryBoundary>
    </Screen>
  );
}
