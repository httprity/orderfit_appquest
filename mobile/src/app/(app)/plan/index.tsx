import { useRouter } from 'expo-router';
import { View } from 'react-native';

import { Banner, Button, Card, Pill, QueryBoundary, Screen, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useSubscription, useUnsubscribe, useRole, canApprove, hasDisclosedPrice } from '@/lib/api/hooks';
import type { SubscriptionState } from '@/lib/api/applink';
import { usePrefs } from '@/lib/i18n';
import { frequencyKey, subStateKey } from '@/lib/status';

const tone = (s: SubscriptionState) => (s === 'REGISTERED' || s === 'TRIAL' ? 'good' : s === 'TEMPORARY_BLOCKED' ? 'bad' : 'neutral') as 'good' | 'bad' | 'neutral';

export default function Plan() {
  const { t, colors } = usePrefs();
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
      <Pill tone="neutral">{t('sandboxBadge')}</Pill>
      <Banner tone="soft">{t('telcoAlerts')}</Banner>
      <QueryBoundary q={q}>
        {(s) => {
          const linked = s.state === 'REGISTERED' || s.state === 'TRIAL';
          return (
            <>
              <Card style={{ padding: 0, overflow: 'hidden' }}>
                <SummaryRow label={t('planState')} value={t(subStateKey(s.state))} />
                <SummaryRow label={t('phone')} value={s.msisdn_display ?? '—'} />
                <SummaryRow label={t('planName')} value={s.plan.name} />
                <SummaryRow label={t('planAmount')} value={s.plan.amount_bdt === 'TBD' ? t('priceTbd') : `৳${s.plan.amount_bdt}`} />
                <SummaryRow label={t('planFrequency')} value={freqText(s.plan.frequency)} last />
              </Card>
              <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
                <Pill tone={tone(s.state)}>{t(subStateKey(s.state))}</Pill>
                <T style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 12 }}>{t('sandboxBadge')}</T>
              </View>
              {!authorized ? <Banner tone="soft">{t('readOnly')}</Banner> : null}
              {authorized && linked ? (
                <>
                  {hasDisclosedPrice(s.plan.amount_bdt) ? <Button label={t('payTitle')} onPress={() => router.push('/plan/pay')} /> : <Banner tone="soft">{t('paymentUnavailable')}</Banner>}
                  <Button variant="outline" tone="danger" label={t('unsubscribe')} busy={unsub.isPending} onPress={() => unsub.mutate()} />
                </>
              ) : authorized ? (
                <Button label={t('linkNumber')} onPress={() => router.push('/plan/link-number')} />
              ) : null}
              {unsub.isError ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
            </>
          );
        }}
      </QueryBoundary>
    </Screen>
  );
}
