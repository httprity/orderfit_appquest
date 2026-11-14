import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { CashChart } from '@/components/CashChart';
import { Banner, Button, Card, DayChips, Pill, QueryBoundary, Screen, StickyBar, StopSlider, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, useDeal, useEvaluation, useOverview, useRole, useSeries } from '@/lib/api/hooks';
import { formatMoney, formatPercent } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Negotiate() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const ev = useEvaluation(deal.data?.live_evaluation_id ?? null, id);
  const ov = useOverview();
  const [index, setIndex] = useState<number | null>(null);
  const [delay, setDelay] = useState('0');

  const stops = (ev.data?.option_catalogue ?? []).filter((o) => o.parameters.kind === 'accept');
  const recIdx = stops.findIndex((o) => o.option_key === ev.data?.recommended_option_key);
  const cur = index ?? (recIdx >= 0 ? recIdx : 0);
  const option = stops[cur];
  const base = option?.scenarios.find((s) => s.scenario === 'base');
  const series = useSeries(option ? ev.data?.id : null, option?.option_key ?? 'as_is');
  const chips = (ov.data?.delay_sensitivity ?? []).map((s) => ({ key: String(s.delay_days), label: String(s.delay_days) }));
  const sens = ov.data?.delay_sensitivity.find((s) => String(s.delay_days) === delay);

  const bar = (
    <StickyBar>
      <Button
        label={t('sendTerms')}
        disabled={!option || !canWrite(role) || !deal.data?.allowed_actions.includes('prepare_bundle')}
        onPress={() => option && router.push({ pathname: '/deals/[id]/approve', params: { id, optionKey: option.option_key } })}
      />
    </StickyBar>
  );

  return (
    <Screen title={t('paymentTerms')} back bar={bar}>
      <QueryBoundary q={ev}>
        {() => (
          <>
            {option && base ? (
              <>
                <Card tone={base.hard_feasible ? 'good' : 'bad'} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                  <View style={{ flex: 1 }}>
                    <T style={{ color: colors.muted, fontSize: 12 }}>{t('minCash')}</T>
                    <T fig style={{ fontFamily: fonts.figXBold, fontSize: 24 }}>{formatMoney(base.lowest_balance_minor)}</T>
                  </View>
                  <Pill tone={base.hard_feasible ? 'good' : 'bad'}>{base.hard_feasible ? t('safe') : t('unsafe')}</Pill>
                </Card>
                <QueryBoundary q={series}>
                  {(s) => (
                    <Card style={{ paddingBottom: 8, borderRadius: 18 }}>
                      <CashChart
                        points={s.points}
                        breachDate={base.first_breach_date}
                        unsafe={!base.hard_feasible}
                        minLabel={formatMoney(base.lowest_balance_minor)}
                        reserveLabel={`${t('reserveLabel')} ${formatMoney(s.points[0]?.reserve_minor)}`}
                        markers={[]}
                      />
                    </Card>
                  )}
                </QueryBoundary>
              </>
            ) : null}
            {option ? (
              <Card style={{ gap: 6 }}>
                <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <T style={{ fontFamily: fonts.textBold, fontSize: 16, flex: 1 }}>{t('advanceQ')}</T>
                  <T fig style={{ color: colors.tealDark, fontFamily: fonts.figBold }}>{formatPercent(option.parameters.deposit_pct)}</T>
                </View>
                <StopSlider stops={stops.map((o) => formatPercent(o.parameters.deposit_pct))} index={cur} onChange={setIndex} />
              </Card>
            ) : null}
            <T style={{ fontFamily: fonts.textBold }}>{t('whichDay')}</T>
            <DayChips items={chips} value={delay} onChange={setDelay} />
            {sens ? (
              <Card tone={sens.status === 'safe' ? 'good' : sens.status === 'warning' ? 'warn' : 'bad'}>
                <T fig style={{ fontFamily: fonts.figXBold, fontSize: 18 }}>{formatMoney(sens.projected_trough_minor)}</T>
                <T style={{ color: colors.muted }}>{sens.recommendation}</T>
              </Card>
            ) : null}
            {!canWrite(role) ? <Banner tone="warn">{t('noPermission')}</Banner> : null}
          </>
        )}
      </QueryBoundary>
    </Screen>
  );
}
