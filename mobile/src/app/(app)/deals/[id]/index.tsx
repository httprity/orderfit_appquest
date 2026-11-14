import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { CashChart, type ChartMarker } from '@/components/CashChart';
import { Banner, Button, Card, Loading, Pill, QueryBoundary, Screen, Segmented, Sheet, StickyBar, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, useCashEvents, useDeal, useEvaluation, useOverview, useRole, useSeries } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

type Tab = 'none' | 'asis' | 'new';

export default function Verdict() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, lang, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const evalId = deal.data?.live_evaluation_id ?? null;
  const ev = useEvaluation(evalId, id);
  const events = useCashEvents();
  const ov = useOverview();
  const names = useCustomerNames();
  const [tab, setTab] = useState<Tab>('new');
  const [sheet, setSheet] = useState(false);

  const evaluation = ev.data;
  const recommended = evaluation?.recommended_option_key ?? evaluation?.ranked_candidates[0]?.option_key ?? 'as_is';
  const optionKey = tab === 'new' ? recommended : 'as_is';
  const series = useSeries(evalId, optionKey);
  const option = tab === 'new' ? evaluation?.option_catalogue?.find((o) => o.option_key === recommended) ?? evaluation?.ranked_candidates[0] : evaluation?.as_is;
  const base = option?.scenarios.find((s) => s.scenario === 'base');
  const unsafe = tab === 'none' ? false : base ? !base.hard_feasible : false;
  const markers: ChartMarker[] = (events.data?.items ?? []).slice(0, 5).map((e) => ({ date: e.event.event_date, label: (e.event.description ?? e.event.kind).slice(0, 6), tone: e.event.direction === 'in' ? 'in' : 'out' }));
  const points = series.data?.points.map((p) => (tab === 'none' ? { ...p, candidate_trough_minor: p.baseline_trough_minor } : p)) ?? [];
  const minValue = tab === 'none' ? ov.data?.delay_sensitivity[0]?.projected_trough_minor : base?.lowest_balance_minor;

  const st = deal.data ? dealStatus(deal.data.status) : null;
  const canNegotiate = canWrite(role) && !!deal.data?.allowed_actions.includes('whatif');
  const canSend = !!deal.data?.allowed_actions.includes('prepare_bundle');

  const bar = deal.data ? (
    <StickyBar>
      {canNegotiate ? <Button label={t('fixTerms')} onPress={() => router.push({ pathname: '/deals/[id]/negotiate', params: { id } })} /> : null}
      <Button variant="outline" label={t('smsThread')} onPress={() => router.push({ pathname: '/deals/[id]/thread', params: { id } })} />
    </StickyBar>
  ) : undefined;

  return (
    <Screen title={deal.data ? `${t('cashCheck')} · ${deal.data.public_ref}` : t('cashCheck')} back bar={bar}>
      <QueryBoundary q={deal}>
        {(d) => (
          <>
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
              <View style={{ flex: 1, paddingRight: 10 }}>
                {d.inputs.customer_id && names[d.inputs.customer_id] ? <T style={{ fontFamily: fonts.textBold }}>{names[d.inputs.customer_id]}</T> : null}
                <T fig style={{ color: colors.muted }}>{formatMoney(d.order_value_minor)}</T>
              </View>
              {st ? <Pill tone={st.tone}>{t(st.key)}</Pill> : null}
            </View>
            {d.is_stale || evaluation?.is_stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
            {d.findings.map((f) => (
              <Banner key={f.code} tone={f.blocking ? 'bad' : 'warn'}>{f.message}</Banner>
            ))}
            {!evalId ? (
              <Banner tone="soft">{d.status === 'computing' ? t('computing') : t('emptyGeneric')}</Banner>
            ) : (
              <>
                <Segmented
                  value={tab}
                  onChange={setTab}
                  items={[
                    { key: 'none', label: t('tabNoOrder') },
                    { key: 'asis', label: t('tabAsIs') },
                    { key: 'new', label: t('tabNew') },
                  ]}
                />
                <Card tone={unsafe ? 'bad' : 'good'}>
                  <Pill tone={unsafe ? 'bad' : 'good'}>{unsafe ? t('unsafe') : t('safe')}</Pill>
                  <T style={{ color: colors.muted, fontSize: 12, marginTop: 8 }}>{t('minCash')}</T>
                  <T fig style={{ fontFamily: fonts.figXBold, fontSize: 26, color: unsafe ? colors.red : colors.green }}>{formatMoney(minValue)}</T>
                  {unsafe && base?.first_breach_date ? (
                    <T style={{ color: colors.muted }}>{`${t('firstShortfall')}: ${formatDay(base.first_breach_date, lang)}`}</T>
                  ) : null}
                </Card>
                <QueryBoundary q={series}>
                  {() => (
                    <Card style={{ padding: 14, paddingBottom: 8, borderRadius: 18 }}>
                      <CashChart points={points} breachDate={unsafe ? base?.first_breach_date ?? null : null} unsafe={unsafe} minLabel={formatMoney(minValue)} reserveLabel={`${t('reserveLabel')} ${formatMoney(points[0]?.reserve_minor)}`} markers={markers} showBaseline={tab !== 'none'} />
                    </Card>
                  )}
                </QueryBoundary>
                {unsafe ? <Banner tone="bad">{t('whyProblem')}</Banner> : null}
                <Button variant="outline" label={t('howCalc')} onPress={() => setSheet(true)} />
                {!canSend && d.status === 'awaiting_approval' ? <Banner tone="soft">{t('noPermission')}</Banner> : null}
              </>
            )}
            {ev.isLoading ? <Loading /> : null}
          </>
        )}
      </QueryBoundary>
      <Sheet open={sheet} onClose={() => setSheet(false)} title={t('calcKicker')} closeLabel={t('gotIt')}>
        <T style={{ fontFamily: fonts.textBold }}>{t('rule1T')}</T>
        <T style={{ color: colors.muted, marginBottom: 10 }}>{t('rule1B')}</T>
        <T style={{ fontFamily: fonts.textBold }}>{t('rule2T')}</T>
        <T style={{ color: colors.muted, marginBottom: 10 }}>{t('rule2B')}</T>
        <T style={{ color: colors.muted }}>{t('projNote')}</T>
      </Sheet>
    </Screen>
  );
}
