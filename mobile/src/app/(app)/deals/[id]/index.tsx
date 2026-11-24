import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { OrderReview } from '@/components/OrderReview';
import { ResultSummary } from '@/components/ResultSummary';
import { config } from '@/lib/config';
import { ApiError, NetworkError, newIdempotencyKey } from '@/lib/api/client';
import type { ChartMarker } from '@/components/CashChart';
import { CalculationDetails, CashResult, ResultChart } from '@/components/CashResult';
import { Banner, Button, Field, List, Pill, QueryBoundary, Row, Screen, Segmented, Sheet, StickyBar, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canWrite, demoAdvanceTerms, fitCurrent, fitInput, useCashEvents, useDeal, useEvaluation, useFitPreview, useReopenOrder, useRole, useSeries } from '@/lib/api/hooks';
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
  const [selectedTab, setSelectedTab] = useState<{ tab: Tab; at: number } | null>(null);
  const customPreview = useFitPreview(id);

  const evaluation = ev.data;
  // An unsaved fitted plan from the payment-terms screen is previewed under New terms.
  const preview = fitCurrent(customPreview.preview?.result, deal.data, evaluation) ? customPreview.preview : null;
  const defaultTab: Tab = evaluation?.recommended_option_key ? 'new' : 'asis';
  const tab = selectedTab && (!preview || selectedTab.at > preview.at) ? selectedTab.tab : preview ? 'new' : defaultTab;
  const setTab = (next: Tab) => setSelectedTab({ tab: next, at: Date.now() });
  const custom = tab === 'new' ? preview?.result : undefined;
  const recommended = evaluation?.recommended_option_key ?? evaluation?.ranked_candidates[0]?.option_key ?? 'as_is';
  const optionKey = tab === 'new' ? recommended : 'as_is';
  const series = useSeries(evalId, optionKey);
  const option = tab === 'new' ? evaluation?.option_catalogue?.find((o) => o.option_key === recommended) ?? evaluation?.ranked_candidates[0] : evaluation?.as_is;
  const savedBase = (tab === 'none' ? evaluation?.baseline : option?.scenarios)?.find((s) => s.scenario === 'base');
  const base = custom ? { lowest_balance_minor: custom.lowest_balance_minor, first_breach_date: custom.first_breach_date, hard_feasible: custom.hard_feasible } : savedBase;
  const unsafe = base?.hard_feasible === false;
  const datedEvents = (events.data?.items ?? []).filter((e) => !e.voided_at && (tab === 'none' ? !e.event.deal_id : e.event.deal_id === id || !e.event.deal_id))
    .filter((e) => series.data?.points.some((point) => point.date === e.event.event_date))
    .filter((e) => config.dataMode !== 'mock' || id !== 'deal-a104' || tab !== 'asis' || !['order_deposit', 'order_final_receipt'].includes(e.event.kind))
    .sort((a, b) => a.event.event_date.localeCompare(b.event.event_date));
  const customDates = new Set(custom?.series.points.map((p) => p.date));
  const listed = custom
    ? custom.flows.filter((f) => customDates.has(f.date)).map((f) => ({ id: f.key, date: f.date, direction: f.direction, amount: f.amountMinor, title: f.kind === 'customer_advance' ? t('advance') : f.kind === 'customer_milestone' ? t('milestone') : f.kind === 'customer_remaining' ? t('rest') : `${[f.label ?? t(f.direction === 'in' ? 'inflow' : 'outflow'), f.counterparty].filter(Boolean).join(' · ')}${f.proposed ? ` (${t('proposedTag')})` : ''}` }))
    : datedEvents.map(({ id: eventId, event }) => ({ id: eventId, date: event.event_date, direction: event.direction, amount: event.amount_minor, title: event.description ?? t(event.direction === 'in' ? 'inflow' : 'outflow') }));
  const markers: ChartMarker[] = listed.map((e) => ({ date: e.date, tone: e.direction === 'in' ? 'in' : 'out' }));
  const points = custom ? custom.series.points : series.data?.points.map((p) => (tab === 'none' ? { ...p, candidate_trough_minor: p.baseline_trough_minor } : p)) ?? [];
  const minValue = base?.lowest_balance_minor;
  const currency = deal.data?.currency;
  const advance = tab === 'none' || custom ? undefined : demoAdvanceTerms(evaluation?.id, option?.option_key);
  const reserve = points[0]?.reserve_minor;

  const st = deal.data ? dealStatus(deal.data.status) : null;
  const canNegotiate = !!evaluation && (evaluation.option_catalogue?.length ?? evaluation.ranked_candidates.length) > 0;

  const bar = deal.data ? (
    <StickyBar>
      {canNegotiate ? <Button trailingIcon="chevron" label={t('fixTerms')} onPress={() => router.push({ pathname: '/deals/[id]/negotiate', params: { id } })} /> : null}
      <Button variant="outline" trailingIcon="message" label={t('smsThread')} onPress={() => router.push({ pathname: '/deals/[id]/thread', params: { id } })} />
    </StickyBar>
  ) : undefined;

  return (
    <Screen title={t('cashCheck')} back bar={bar}>
      <QueryBoundary q={deal}>
        {(d) => (
          <>
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
              <T style={{ flex: 1, color: colors.muted, paddingRight: 10 }}>{[d.public_ref, names[d.inputs.customer_id ?? '']].filter(Boolean).join(' · ')}</T>
              <T fig style={{ fontFamily: fonts.figBold, fontSize: 16 }}>{formatMoney(d.order_value_minor, d.currency)}</T>
            </View>
            <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
              {st ? <Pill tone={st.tone}>{t(st.key)}</Pill> : null}
              {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
            </View>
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
                <Segmented
                  value={tab}
                  onChange={setTab}
                  items={[
                    { key: 'none', label: t('tabNoOrder'), sub: saved.baseline[0] ? formatMoney(saved.baseline.find((s) => s.scenario === 'base')?.lowest_balance_minor, currency) : undefined },
                    { key: 'asis', label: t('tabAsIs') },
                    ...(saved.recommended_option_key || saved.ranked_candidates.length || preview ? [{ key: 'new' as const, label: t('tabNew') }] : []),
                  ]}
                />
                {custom ? (
                  <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                    <Pill tone="neutral">{t('fittedLabel')}</Pill>
                    <Button variant="outline" label={t('backToRecommended')} onPress={() => { customPreview.clear(); setTab(saved.recommended_option_key || saved.ranked_candidates.length ? 'new' : 'asis'); }} />
                  </View>
                ) : null}
                <CashResult minimum={minValue} firstBreach={base?.first_breach_date} unsafe={unsafe} currency={currency}>
                  <QueryBoundary q={series}>
                    {() => <ResultChart points={points} firstBreach={base?.first_breach_date} unsafe={unsafe} minimum={minValue} currency={currency} markers={markers} showBaseline={tab !== 'none'} />}
                  </QueryBoundary>
                </CashResult>
                <CalculationDetails />
                {listed.length > 0 ? (
                  <List>
                    {unsafe ? <T style={{ padding: 12, fontFamily: fonts.textBold }}>{t('whyProblem')}</T> : null}
                    {listed.map((e) => <Row key={e.id} icon={e.direction === 'in' ? 'wallet' : 'receipt'} title={e.title} sub={formatDay(e.date, lang)} right={<T fig>{e.direction === 'out' ? '−' : '+'}{formatMoney(e.amount, currency)}</T>} />)}
                  </List>
                ) : null}
                {base ? <ResultSummary text={[
                  `OrderFit · ${d.public_ref}`,
                  `${t('savedAt')}: ${formatDay(saved.evaluated_at, lang, true)} · ${d.currency}`,
                  `${t('orderValue')}: ${formatMoney(d.order_value_minor, currency)}`,
                  ...(custom ? custom.payments.map((p) => `${t(p.key === 'advance' ? 'advance' : p.key === 'milestone' ? 'milestone' : 'rest')} ${fitInput.formatBps(p.bps)}: ${formatMoney(p.amountMinor, currency)} · ${formatDay(p.date, lang, true)}`) : []),
                  advance ? `${t(advance.day === 1 ? 'advanceDayOne' : 'advanceDayEight')}: ${formatMoney(advance.amountMinor, currency)}` :
                    tab !== 'none' && option?.parameters.deposit_pct ? `${t('advance')}: ${option.parameters.deposit_pct}%` : null,
                  `${custom ? t('fittedLabel') : t(tab === 'none' ? 'tabNoOrder' : tab === 'asis' ? 'tabAsIs' : 'tabNew')}: ${t(unsafe ? 'unsafe' : 'safe')}`,
                  `${t('minCash')}: ${formatMoney(minValue, currency)}`,
                  reserve ? `${t('reserveLabel')}: ${formatMoney(reserve, currency)}` : null,
                  base.first_breach_date ? `${t('firstShortfall')}: ${formatDay(base.first_breach_date, lang, true)}` : null,
                  d.is_stale || saved.is_stale ? t('stale') : null,
                  config.dataMode === 'mock' ? t('demoData') : null,
                ].filter(Boolean).join('\n')} /> : null}
                <T style={{ color: colors.muted, fontSize: 12 }}>{t('savedAt')} · {formatDay(saved.evaluated_at, lang, true)} · {d.currency}</T>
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
    </Screen>
  );
}
