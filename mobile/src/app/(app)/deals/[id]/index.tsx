import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { OrderReview } from '@/components/OrderReview';
import { ResultSummary } from '@/components/ResultSummary';
import { config } from '@/lib/config';
import { ApiError, NetworkError, newIdempotencyKey } from '@/lib/api/client';
import { CashChart, type ChartMarker } from '@/components/CashChart';
import { Banner, Button, Card, Field, List, Pill, QueryBoundary, Row, Screen, Segmented, Sheet, StickyBar, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, demoAdvanceTerms, useCashEvents, useDeal, useEvaluation, useReopenOrder, useRole, useSeries } from '@/lib/api/hooks';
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
  const reopen = useReopenOrder(deal.data);
  const reopenKey = useRef<{ reason: string; key: string } | null>(null);
  const [reopenOpen, setReopenOpen] = useState(false);
  const [reason, setReason] = useState('');
  const evalId = deal.data?.live_evaluation_id ?? null;
  const ev = useEvaluation(evalId, id);
  const events = useCashEvents();
  const names = useCustomerNames();
  const [selectedTab, setTab] = useState<Tab | null>(null);
  const [sheet, setSheet] = useState(false);

  const evaluation = ev.data;
  const tab = selectedTab ?? (evaluation?.recommended_option_key ? 'new' : 'asis');
  const recommended = evaluation?.recommended_option_key ?? evaluation?.ranked_candidates[0]?.option_key ?? 'as_is';
  const optionKey = tab === 'new' ? recommended : 'as_is';
  const series = useSeries(evalId, optionKey);
  const option = tab === 'new' ? evaluation?.option_catalogue?.find((o) => o.option_key === recommended) ?? evaluation?.ranked_candidates[0] : evaluation?.as_is;
  const base = (tab === 'none' ? evaluation?.baseline : option?.scenarios)?.find((s) => s.scenario === 'base');
  const unsafe = base?.hard_feasible === false;
  const datedEvents = (events.data?.items ?? []).filter((e) => !e.voided_at && (tab === 'none' ? !e.event.deal_id : e.event.deal_id === id || !e.event.deal_id))
    .filter((e) => series.data?.points.some((point) => point.date === e.event.event_date))
    .filter((e) => config.dataMode !== 'mock' || id !== 'deal-a104' || tab !== 'asis' || !['order_deposit', 'order_final_receipt'].includes(e.event.kind))
    .sort((a, b) => a.event.event_date.localeCompare(b.event.event_date));
  const markers: ChartMarker[] = datedEvents.map((e) => ({ date: e.event.event_date, tone: e.event.direction === 'in' ? 'in' : 'out' }));
  const points = series.data?.points.map((p) => (tab === 'none' ? { ...p, candidate_trough_minor: p.baseline_trough_minor } : p)) ?? [];
  const minValue = base?.lowest_balance_minor;
  const currency = deal.data?.currency;
  const advance = tab === 'none' ? undefined : demoAdvanceTerms(evaluation?.id, option?.option_key);
  const reserve = points[0]?.reserve_minor;

  const st = deal.data ? dealStatus(deal.data.status) : null;
  const canNegotiate = !!evaluation && (evaluation.option_catalogue?.length ?? evaluation.ranked_candidates.length) > 0;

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
                <T fig style={{ color: colors.muted }}>{formatMoney(d.order_value_minor, d.currency)}</T>
              </View>
              {st ? <Pill tone={st.tone}>{t(st.key)}</Pill> : null}
            </View>
            {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
            {ev.error instanceof NetworkError && evaluation ? <Banner tone="warn">{t('offlineSaved')}</Banner> : null}
            {d.is_stale || evaluation?.is_stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
            {canWrite(role) && d.allowed_actions.includes('reopen_for_review') ? <Button variant="outline" label={t('reopenOrder')} onPress={() => setReopenOpen(true)} /> : null}
            {d.findings.map((f) => (
              <Banner key={f.code} tone={f.blocking ? 'bad' : 'warn'}>{f.message}</Banner>
            ))}
            {!evalId || (d.status === 'awaiting_confirm' && d.allowed_actions.includes('review')) ? (
              d.allowed_actions.includes('review') ? <OrderReview deal={d} writable={canWrite(role) && (d.status === 'ingesting' || d.allowed_actions.includes('confirm'))} /> : <Banner tone="soft">{d.status === 'computing' ? t('computing') : t('emptyGeneric')}</Banner>
            ) : (
              <QueryBoundary q={ev}>
                {(saved) => <>
                <T style={{ color: colors.muted }}>{t('savedAt')}: {formatDay(saved.evaluated_at, lang, true)} · {d.currency}</T>
                <Segmented
                  value={tab}
                  onChange={setTab}
                  items={[
                    { key: 'none', label: t('tabNoOrder') },
                    { key: 'asis', label: t('tabAsIs') },
                    ...(saved.recommended_option_key || saved.ranked_candidates.length ? [{ key: 'new' as const, label: t('tabNew') }] : []),
                  ]}
                />
                {base ? <Card tone={unsafe ? 'bad' : 'good'}>
                  <Pill tone={unsafe ? 'bad' : 'good'}>{unsafe ? t('unsafe') : t('safe')}</Pill>
                  <T style={{ color: colors.muted, fontSize: 12, marginTop: 8 }}>{t('minCash')}</T>
                  <T fig style={{ fontFamily: fonts.figXBold, fontSize: 26, color: unsafe ? colors.red : colors.green }}>{formatMoney(minValue, currency)}</T>
                  {unsafe && base?.first_breach_date ? (
                    <T style={{ color: colors.muted }}>{`${t('firstShortfall')}: ${formatDay(base.first_breach_date, lang)}`}</T>
                  ) : null}
                </Card> : null}
                <QueryBoundary q={series}>
                  {() => (
                    <Card style={{ padding: 14, paddingBottom: 8, borderRadius: 18 }}>
                      <CashChart points={points} breachDate={unsafe ? base?.first_breach_date ?? null : null} unsafe={unsafe} minLabel={formatMoney(minValue, currency)} reserveLabel={`${t('reserveLabel')} ${formatMoney(reserve, currency)}`} markers={markers} showBaseline={tab !== 'none'} />
                    </Card>
                  )}
                </QueryBoundary>
                {datedEvents.length > 0 ? (
                  <List>
                    {datedEvents.map(({ id: eventId, event }) => <Row key={eventId} icon={event.direction === 'in' ? 'wallet' : 'receipt'} title={event.description ?? t(event.direction === 'in' ? 'inflow' : 'outflow')} sub={formatDay(event.event_date, lang)} right={<T fig>{event.direction === 'out' ? '−' : '+'}{formatMoney(event.amount_minor, currency)}</T>} />)}
                  </List>
                ) : null}
                {base ? <ResultSummary text={[
                  `OrderFit · ${d.public_ref}`,
                  `${t('savedAt')}: ${formatDay(saved.evaluated_at, lang, true)} · ${d.currency}`,
                  `${t('orderValue')}: ${formatMoney(d.order_value_minor, currency)}`,
                  advance ? `${t(advance.day === 1 ? 'advanceDayOne' : 'advanceDayEight')}: ${formatMoney(advance.amountMinor, currency)}` :
                    tab !== 'none' && option?.parameters.deposit_pct ? `${t('advance')}: ${option.parameters.deposit_pct}%` : null,
                  `${t(tab === 'none' ? 'tabNoOrder' : tab === 'asis' ? 'tabAsIs' : 'tabNew')}: ${t(unsafe ? 'unsafe' : 'safe')}`,
                  `${t('minCash')}: ${formatMoney(minValue, currency)}`,
                  reserve ? `${t('reserveLabel')}: ${formatMoney(reserve, currency)}` : null,
                  base.first_breach_date ? `${t('firstShortfall')}: ${formatDay(base.first_breach_date, lang, true)}` : null,
                  d.is_stale || saved.is_stale ? t('stale') : null,
                  config.dataMode === 'mock' ? t('demoData') : null,
                ].filter(Boolean).join('\n')} /> : null}
                {unsafe ? <Banner tone="bad">{t('whyProblem')}</Banner> : null}
                <Button variant="outline" label={t('howCalc')} onPress={() => setSheet(true)} />
                </>}
              </QueryBoundary>
            )}
          </>
        )}
      </QueryBoundary>
      <Sheet open={reopenOpen} onClose={() => setReopenOpen(false)} title={t('reopenOrder')} closeLabel={t('cancel')}>
        <Field label={t('reviewReason')} value={reason} onChangeText={setReason} multiline />
        {reopen.error ? <Banner tone="bad">{t(reopen.error instanceof ApiError && reopen.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
        <Button label={t('reopenOrder')} busy={reopen.isPending} disabled={!reason.trim()} onPress={() => {
          const value = reason.trim();
          if (reopenKey.current?.reason !== value) reopenKey.current = { reason: value, key: newIdempotencyKey() };
          reopen.mutate(reopenKey.current, { onSuccess: () => { setReopenOpen(false); setReason(''); } });
        }} />
      </Sheet>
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
