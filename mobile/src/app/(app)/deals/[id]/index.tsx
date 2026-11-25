import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { OrderReview } from '@/components/OrderReview';
import { ResultSummary } from '@/components/ResultSummary';
import { config } from '@/lib/config';
import { ApiError, NetworkError, newIdempotencyKey } from '@/lib/api/client';
import type { ChartMarker } from '@/components/CashChart';
import { CalculationDetails, ResultChart } from '@/components/CashResult';
import { BigNumber, Disclosure } from '@/components/OrderFitting';
import { Banner, Button, Card, Field, List, Pill, QueryBoundary, Row, Screen, Segmented, Sheet, StickyBar, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import type { SeriesPoint } from '@/lib/api/generated-api';
import {
  approvalOf, canApprove, canWrite, cashDifference, fitCurrent, fitInput, useCashEvents, useDeal, useEvaluation, useFitPreview, useOrder, useReopenOrder, useRole, useSaveFitPlan, useSavedFitPlan, useSeries,
  type FitResult,
} from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs, type StringKey } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

type Tab = 'none' | 'asis' | 'new';
type Compare = 'none' | 'asis';
type Item = { id: string; date: string; direction: 'in' | 'out'; amount: string; title: string };
/** One scenario's figures, all taken from a single engine result. */
type Scenario = {
  lowest: string; headroom: string; reserve: string | undefined; safe: boolean; conditional: boolean;
  firstBreach: string | null; points: readonly SeriesPoint[]; items: Item[]; showBaseline: boolean;
};

const R = { hero: 24, tile: 20 } as const;
const DEPENDENCY: Record<ReturnType<typeof approvalOf>, StringKey> = { customer: 'depCustomer', supplier: 'depSupplier', operations: 'depOperations' };
const fill = (text: string, values: Record<string, string>) => text.replace(/\{(\w+)\}/g, (_, key: string) => values[key] ?? '');
/** Headroom is lowest − reserve from the engine; a negative headroom is the funding gap (string sign only). */
const gapOf = (headroom: string) => (headroom.startsWith('-') ? headroom.slice(1) : '0');

function StandaloneOrderDraft({ id }: { id: string }) {
  const { t, lang, colors } = usePrefs();
  const order = useOrder(id);
  const names = useCustomerNames();

  return (
    <Screen title={t('cashCheck')} back>
      <QueryBoundary q={order}>
        {(o) => (
          <>
            <View style={{ gap: 6 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
                <T style={{ flex: 1, color: colors.muted }}>{[o.public_ref, names[o.customer_id]].filter(Boolean).join(' · ')}</T>
                <T fig style={{ fontFamily: fonts.figBold, fontSize: 16 }}>{formatMoney(o.order_value_minor, o.currency)}</T>
              </View>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                <Pill tone="neutral">{t('statusDraft')}</Pill>
              </View>
            </View>
            <Card style={{ padding: 0, overflow: 'hidden' }}>
              <SummaryRow label={t('dateOrder')} value={formatDay(o.order_date, lang, true)} />
              <SummaryRow label={t('deliveryDate')} value={formatDay(o.delivery_date, lang, true)} />
              <SummaryRow label={t('paymentDay')} value={`${o.payment_days} ${t('day')} · ${t('paymentAnchor')}`} last={!o.supplier_cost} />
              {o.supplier_cost ? (
                <SummaryRow
                  label={t('costAmount')}
                  value={`${formatMoney(o.supplier_cost.amount_minor, o.currency)} · ${formatDay(o.supplier_cost.event_date, lang, true)}`}
                  last
                />
              ) : null}
            </Card>
            <Banner tone="soft">{t('reserveResolvedSeparately')}</Banner>
          </>
        )}
      </QueryBoundary>
    </Screen>
  );
}

/**
 * Order impact (route: the order's Cash check). Compares the business without the order, the
 * order on its original terms, and the fitted plan previewed from Payment Terms. Every figure
 * on a tab comes from that tab's own scenario.
 */
export default function Verdict() {
  const { id } = useLocalSearchParams<{ id: string }>();
  if (config.dataMode !== 'mock') return <StandaloneOrderDraft id={id} />;
  return <MockVerdict id={id} />;
}

function MockVerdict({ id }: { id: string }) {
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
  const fitPreview = useFitPreview(id);
  const save = useSaveFitPlan(deal.data, ev.data);
  const savedPlan = useSavedFitPlan(id);
  // Original terms and the without-order baseline both come from the evaluation's as-is series.
  const series = useSeries(evalId, 'as_is');
  const [selectedTab, setSelectedTab] = useState<{ tab: Tab; at: number } | null>(null);
  // A preview that already existed when this screen opened is not a "just previewed" plan.
  const [previewAtOpen] = useState(() => fitPreview.preview?.at ?? null);
  const [compare, setCompare] = useState<Compare>('asis');
  const [approvalOpen, setApprovalOpen] = useState(false);
  const [discardOpen, setDiscardOpen] = useState(false);

  const evaluation = ev.data;
  const currency = deal.data?.currency;
  const money = (minor: string | null | undefined) => formatMoney(minor, currency);
  const day = (iso: string | null | undefined, year = false) => formatDay(iso, lang, year);

  // The fitted plan is exactly the scenario previewed from Payment Terms, or else this order's saved
  // proposal. Both are checked against the order's current inputs; nothing is regenerated here.
  const previewed = fitPreview.preview && fitCurrent(fitPreview.preview.result, deal.data, evaluation) ? fitPreview.preview.result : null;
  const savedFit = savedPlan.data && fitCurrent(savedPlan.data, deal.data, evaluation) ? savedPlan.data : null;
  const fitted: FitResult | null = previewed ?? savedFit;
  const justPreviewed = !!previewed && fitPreview.preview!.at !== previewAtOpen && (!selectedTab || selectedTab.at < fitPreview.preview!.at);
  // The Fitted plan tab exists only while a valid fitted scenario exists for this order.
  const tab: Tab = justPreviewed ? 'new' : selectedTab?.tab === 'new' && !fitted ? 'asis' : selectedTab?.tab ?? 'asis';
  const setTab = (next: Tab) => setSelectedTab({ tab: next, at: Date.now() });

  const asisPoints = series.data?.points ?? [];
  const asisBase = evaluation?.as_is.scenarios.find((s) => s.scenario === 'base');
  const baseline = evaluation?.baseline.find((s) => s.scenario === 'base');
  const closeOn = (points: readonly SeriesPoint[], date: string, col: 'candidate_close_minor' | 'baseline_close_minor') => points.find((p) => p.date === date)?.[col];

  const eventItems = (forTab: 'none' | 'asis'): Item[] => (events.data?.items ?? [])
    .filter((e) => !e.voided_at && (forTab === 'none' ? !e.event.deal_id : e.event.deal_id === id || !e.event.deal_id))
    .filter((e) => asisPoints.some((point) => point.date === e.event.event_date))
    .filter((e) => config.dataMode !== 'mock' || id !== 'deal-a104' || forTab !== 'asis' || !['order_deposit', 'order_final_receipt'].includes(e.event.kind))
    .sort((a, b) => a.event.event_date.localeCompare(b.event.event_date))
    .map(({ id: eventId, event }) => ({ id: eventId, date: event.event_date, direction: event.direction, amount: event.amount_minor, title: event.description ?? t(event.direction === 'in' ? 'inflow' : 'outflow') }));

  const scenarios: Record<Tab, Scenario | null> = {
    none: baseline ? {
      lowest: baseline.lowest_balance_minor, headroom: baseline.lowest_headroom_minor, reserve: asisPoints[0]?.reserve_minor, safe: baseline.hard_feasible, conditional: false,
      firstBreach: baseline.first_breach_date, points: asisPoints.map((p) => ({ ...p, candidate_trough_minor: p.baseline_trough_minor, candidate_close_minor: p.baseline_close_minor })),
      items: eventItems('none'), showBaseline: false,
    } : null,
    asis: asisBase ? {
      lowest: asisBase.lowest_balance_minor, headroom: asisBase.lowest_headroom_minor, reserve: asisPoints[0]?.reserve_minor, safe: asisBase.hard_feasible, conditional: false,
      firstBreach: asisBase.first_breach_date, points: asisPoints, items: eventItems('asis'), showBaseline: true,
    } : null,
    new: fitted ? {
      lowest: fitted.lowest_balance_minor, headroom: fitted.lowest_headroom_minor, reserve: fitted.reserve_minor, safe: fitted.hard_feasible, conditional: fitted.state === 'conditional',
      firstBreach: fitted.first_breach_date, points: fitted.series.points, showBaseline: true,
      items: fitted.flows.filter((f) => fitted.series.points.some((p) => p.date === f.date)).map((f) => ({
        id: f.key, date: f.date, direction: f.direction, amount: f.amountMinor,
        title: f.kind === 'customer_advance' ? t('advance') : f.kind === 'customer_milestone' ? t('milestone') : f.kind === 'customer_remaining' ? t('rest')
          : `${[f.label ?? t(f.direction === 'in' ? 'inflow' : 'outflow'), f.counterparty].filter(Boolean).join(' · ')}${f.proposed ? ` (${t('proposedTag')})` : ''}`,
      })),
    } : null,
  };
  const active = scenarios[tab];

  // Fitted plan can be compared with the original terms: put that line where the baseline goes.
  const chartPoints = active && tab === 'new' && compare === 'asis' && asisPoints.length
    ? (() => {
      const byDate = new Map(asisPoints.map((p) => [p.date, p]));
      let last = asisPoints[asisPoints.length - 1];
      return active.points.map((p) => {
        const o = byDate.get(p.date);
        if (o) last = o;
        return { ...p, baseline_trough_minor: o ? o.candidate_trough_minor : last.candidate_close_minor, baseline_close_minor: o ? o.candidate_close_minor : last.candidate_close_minor };
      });
    })()
    : active?.points ?? [];
  // One vertical scale for every tab (pixels only), so switching tabs compares like with like.
  const allValues = [...asisPoints.flatMap((p) => [p.candidate_trough_minor, p.baseline_trough_minor, p.reserve_minor]), ...(fitted?.series.points.map((p) => p.candidate_trough_minor) ?? [])].map(Number);
  const domain = allValues.length ? { lo: Math.min(...allValues), hi: Math.max(...allValues) } : undefined;

  const st = deal.data ? dealStatus(deal.data.status) : null;
  const canNegotiate = !!evaluation && (evaluation.option_catalogue?.length ?? evaluation.ranked_candidates.length) > 0;
  const approver = canApprove(role);
  const toTerms = () => router.push({ pathname: '/deals/[id]/negotiate', params: { id } });
  /** Discard the fitted plan shown: the preview, or (with permission) the saved proposal it came from. */
  const discard = () => {
    const done = () => { setDiscardOpen(false); setTab('asis'); };
    if (previewed) { fitPreview.clear(); done(); return; }
    if (savedFit && canWrite(role)) save.mutate({ kind: 'remove' }, { onSuccess: done });
  };

  // Contextual primary action for the active scenario and its verdict.
  const cta = !active || tab === 'none' ? null
    : tab === 'asis' ? (active.safe
      ? { label: t('ctaProceed'), onPress: () => router.push({ pathname: '/deals/[id]/approve', params: { id, optionKey: 'as_is' } }), needsApproval: true }
      : canNegotiate ? { label: t('ctaFindSafe'), onPress: toTerms, needsApproval: false } : null)
      : !active.safe ? { label: t('ctaAdjust'), onPress: toTerms, needsApproval: false }
        : { label: t(active.conditional ? 'ctaSubmitPlan' : 'ctaProceed'), onPress: () => { save.reset(); setApprovalOpen(true); }, needsApproval: true };
  const ctaBlocked = !!cta?.needsApproval && !approver;

  const bar = deal.data ? (
    <StickyBar>
      {ctaBlocked ? <T style={{ color: colors.muted, fontSize: 12, textAlign: 'center' }}>{t('noPermission')}</T> : null}
      {cta ? <Button trailingIcon="chevron" label={cta.label} disabled={ctaBlocked} onPress={cta.onPress} /> : null}
      <Button variant="outline" trailingIcon="message" label={t('smsThread')} onPress={() => router.push({ pathname: '/deals/[id]/thread', params: { id } })} />
    </StickyBar>
  ) : undefined;

  return (
    <Screen title={t('cashCheck')} back bar={bar}>
      <QueryBoundary q={deal}>
        {(d) => (
          <>
            <View style={{ gap: 6 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
                <T style={{ flex: 1, color: colors.muted }}>{[d.public_ref, names[d.inputs.customer_id ?? '']].filter(Boolean).join(' · ')}</T>
                <T fig style={{ fontFamily: fonts.figBold, fontSize: 16 }}>{formatMoney(d.order_value_minor, d.currency)}</T>
              </View>
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                {st ? <Pill tone={st.tone}>{t(st.key)}</Pill> : null}
                {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
              </View>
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
                {(saved) => (
                  <>
                    <Segmented value={tab} onChange={setTab} items={[
                      { key: 'none', label: t('tabNoOrder') },
                      { key: 'asis', label: t('tabAsIs') },
                      ...(fitted ? [{ key: 'new' as const, label: t('tabNew') }] : []),
                    ]} />
                    <QueryBoundary q={series}>
                      {() => active ? scenarioView(active) : null}
                    </QueryBoundary>
                    <T style={{ color: colors.muted, fontSize: 12 }}>{t('savedAt')} · {day(saved.evaluated_at, true)} · {d.currency}</T>
                  </>
                )}
              </QueryBoundary>
            )}
          </>
        )}
      </QueryBoundary>

      <Sheet open={approvalOpen && !!fitted} onClose={() => setApprovalOpen(false)} title={cta?.label ?? t('ctaSubmitPlan')} closeLabel={t('cancel')} icon="send">
        {fitted ? fittedSummary(fitted, false) : null}
        <Banner tone="warn">{t('approvalNotConnected')}</Banner>
        {save.isSuccess ? <Banner tone="good">{t('saved')}</Banner> : null}
        {save.error ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
        {canWrite(role) && deal.data?.allowed_actions.includes('whatif') ? (
          <Button variant="outline" label={t('savePlan')} busy={save.isPending} disabled={!fitted || save.isSuccess} onPress={() => fitted && save.mutate({ kind: 'save', result: fitted })} />
        ) : null}
      </Sheet>
      <Sheet open={discardOpen && !!fitted} onClose={() => setDiscardOpen(false)} title={t('discardFitted')} closeLabel={t('cancel')} icon="alert">
        <T style={{ color: colors.muted }}>{t(previewed ? 'discardBody' : 'discardSavedBody')}</T>
        {save.error ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
        <Button label={t('discardFitted')} tone="danger" variant="outline" busy={save.isPending} disabled={!previewed && !canWrite(role)} onPress={discard} />
      </Sheet>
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

  /* ---------- one scenario: hero, bento, fitted summary, chart, breakdown ---------- */

  function scenarioView(s: Scenario) {
    const tone = !s.safe ? 'bad' : s.conditional ? 'conditional' : 'good';
    const bg = tone === 'bad' ? colors.redSoft : tone === 'good' ? colors.greenSoft : colors.tealSoft;
    const ink = tone === 'bad' ? colors.redInk : tone === 'good' ? colors.green : colors.tealDark;
    const gap = gapOf(s.headroom);
    const markers: ChartMarker[] = s.items.map((e) => ({ date: e.date, tone: e.direction }));
    const activeLabel = t(tab === 'none' ? 'tabNoOrder' : tab === 'asis' ? 'tabAsIs' : 'tabNew');
    const compareLabel = t(tab === 'new' && compare === 'asis' ? 'tabAsIs' : 'tabNoOrder');
    return (
      <View style={{ gap: 12 }}>
        <View style={{ backgroundColor: bg, borderRadius: R.hero, padding: 18, gap: 6 }}>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <T style={{ color: ink, fontFamily: fonts.textSemi, fontSize: 13, flexShrink: 1 }}>{t(tab === 'new' ? 'afterFitting' : 'projectedLowest')}</T>
            <Pill tone={tone === 'bad' ? 'bad' : tone === 'good' ? 'good' : 'warn'}>{t(tone === 'bad' ? 'unsafe' : tone === 'good' ? 'safe' : 'conditionalPill')}</Pill>
          </View>
          <BigNumber text={money(s.lowest)} size={44} color={ink} />
          <T style={{ color: ink, fontSize: 13 }}>
            {tone === 'bad' ? fill(t('explainUnsafeShort'), { date: day(s.firstBreach, true) }) : t(tone === 'good' ? 'explainSafeShort' : 'explainConditionalShort')}
          </T>
        </View>

        {tab === 'new' && fitted ? fittedMetrics(fitted) : (
          <View style={{ flexDirection: 'row', gap: 12 }}>
            {tile(s.safe ? t('safetyMargin') : t('fundingGap'), money(s.safe ? s.headroom : gap), s.safe ? (s.conditional ? 'conditional' : 'good') : 'bad', s.conditional ? t('dependsOnActions') : undefined)}
            {tile(t('minReserve'), money(s.reserve), 'plain')}
          </View>
        )}

        {tab === 'new' && fitted ? (
          <View style={{ backgroundColor: colors.surface, borderRadius: R.tile, borderWidth: 1, borderColor: colors.line, padding: 16, gap: 10 }}>
            {fittedSummary(fitted, true)}
          </View>
        ) : null}

        <View style={{ backgroundColor: colors.surface, borderRadius: R.tile, borderWidth: 1, borderColor: colors.line, paddingHorizontal: 14, paddingTop: 14, paddingBottom: 8, gap: 8 }}>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12 }}>
            {legend(s.safe ? colors.teal : colors.red, activeLabel, false)}
            {s.showBaseline ? legend(colors.muted, compareLabel, true) : null}
          </View>
          <ResultChart points={chartPoints} firstBreach={s.firstBreach} unsafe={!s.safe} minimum={s.lowest} currency={currency} markers={markers} showBaseline={s.showBaseline} domain={domain} />
          {tab === 'new' ? (
            <Segmented variant="filters" value={compare} onChange={setCompare} items={[{ key: 'none', label: t('tabNoOrder') }, { key: 'asis', label: t('tabAsIs') }]} />
          ) : null}
        </View>

        <Disclosure title={t('showDetails')}>
          {breakdown(s)}
        </Disclosure>
      </View>
    );
  }

  function tile(label: string, value: string, tone: 'bad' | 'good' | 'conditional' | 'plain', sub?: string) {
    const bg = tone === 'bad' ? colors.redSoft : tone === 'good' ? colors.greenSoft : tone === 'conditional' ? colors.tealSoft : colors.surface;
    const ink = tone === 'bad' ? colors.redInk : tone === 'good' ? colors.green : tone === 'conditional' ? colors.tealDark : colors.ink;
    return (
      <View key={label} style={{ flex: 1, minWidth: 0, backgroundColor: bg, borderRadius: R.tile, padding: 16, gap: 4, borderWidth: tone === 'plain' ? 1 : 0, borderColor: colors.line }}>
        <T style={{ color: tone === 'plain' ? colors.muted : ink, fontFamily: fonts.textSemi, fontSize: 12 }}>{label}</T>
        <BigNumber text={value} size={28} color={ink} />
        {sub ? <T style={{ color: colors.amber, fontFamily: fonts.textSemi, fontSize: 11 }}>{sub}</T> : null}
      </View>
    );
  }

  function legend(color: string, label: string, dashed: boolean) {
    return (
      <View key={label} style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
        <View style={{ width: 16, borderTopWidth: 2, borderColor: color, borderStyle: dashed ? 'dashed' : 'solid' }} />
        <T style={{ color: colors.muted, fontSize: 12 }}>{label}</T>
      </View>
    );
  }

  /** Fitted plan bento: original lowest, cash improvement (fitted − original), reserve, advance, remaining gap. */
  function fittedMetrics(r: FitResult) {
    const original = asisBase?.lowest_balance_minor;
    const improvement = cashDifference(r.lowest_balance_minor, original);
    const improved = !!improvement && !improvement.startsWith('-') && improvement !== '0';
    const remaining = gapOf(r.lowest_headroom_minor);
    return (
      <View style={{ gap: 12 }}>
        <View style={{ flexDirection: 'row', gap: 12 }}>
          {tile(t('originalLowest'), money(original), asisBase && !asisBase.hard_feasible ? 'bad' : 'plain')}
          {tile(t('cashImprovement'), improvement === null ? '—' : `${improved ? '+' : ''}${money(improvement)}`, improved ? (r.state === 'conditional' ? 'conditional' : 'good') : 'plain', r.state === 'conditional' ? t('dependsOnActions') : undefined)}
        </View>
        <View style={{ flexDirection: 'row', gap: 12 }}>
          {tile(t('minReserve'), money(r.reserve_minor), 'plain')}
          {tile(t('selectedAdvance'), fitInput.formatBps(r.advanceBps), 'plain')}
        </View>
        {remaining !== '0' ? tile(t('remainingGap'), money(remaining), 'bad') : null}
      </View>
    );
  }

  /** Advance, gap versus original terms, actions and their dependencies. */
  function fittedSummary(r: FitResult, withEdit: boolean) {
    const advance = r.payments.find((p) => p.key === 'advance');
    const deps = [...new Set(r.actions.map((a) => t(DEPENDENCY[approvalOf(a)])))];
    return (
      <View style={{ gap: 10 }}>
        {/* On the tab the advance already has its own tile; the approval sheet shows it here. */}
        {withEdit ? null : <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'flex-end', justifyContent: 'space-between', gap: 8 }}>
          <View>
            <T style={{ color: colors.muted, fontSize: 12 }}>{t('advance')}</T>
            <T fig style={{ fontFamily: fonts.figXBold, fontSize: 28, color: colors.ink }}>{fitInput.formatBps(r.advanceBps)}</T>
          </View>
          <T fig style={{ color: colors.muted, fontSize: 13 }}>{advance ? `${money(advance.amountMinor)} · ${day(advance.date)}` : t('noAdvanceNeeded')}</T>
        </View>}
        <List>
          {asisBase ? <SummaryRow label={t('gapResolved')} value={`${money(gapOf(asisBase.lowest_headroom_minor))} → ${money(r.funding_gap_minor)}`} /> : null}
          <SummaryRow label={t('correctiveActions')} value={r.actions.length ? fill(t('actionsCount'), { n: String(r.actions.length) }) : t('noActions')} last={!deps.length} />
          {deps.length ? <SummaryRow label={t('dependsOnActions')} value={deps.join(' · ')} last /> : null}
        </List>
        {r.actions.map((a) => (
          <T key={a.id} fig style={{ fontSize: 13 }}>{money(a.amountMinor)} · {day(a.fromDate)} → {day(a.toDate)}</T>
        ))}
        {withEdit ? <Button variant="outline" label={t('editFitted')} onPress={toTerms} /> : null}
        {withEdit ? <Button variant="outline" tone="danger" label={t('discardFitted')} onPress={() => { save.reset(); setDiscardOpen(true); }} /> : null}
        {withEdit && !previewed ? <T style={{ color: colors.muted, fontSize: 12 }}>{t('savedPlan')}</T> : null}
      </View>
    );
  }

  /** Full calculation for the active scenario: opening cash, dated flows with running balance, assumptions. */
  function breakdown(s: Scenario) {
    const col = tab === 'none' ? 'baseline_close_minor' : 'candidate_close_minor';
    const points = tab === 'new' ? s.points : asisPoints;
    return (
      <View style={{ gap: 10 }}>
        <List>
          <SummaryRow label={t('openingCash')} value={`${money(deal.data?.opening_cash_minor)} · ${day(points[0]?.date)}`} />
          <SummaryRow label={t('minReserve')} value={money(s.reserve)} last />
        </List>
        {s.items.length ? (
          <List>
            {s.items.map((e) => {
              const after = closeOn(points, e.date, col);
              return <Row key={e.id} icon={e.direction === 'in' ? 'wallet' : 'receipt'} title={e.title} sub={`${day(e.date)}${after ? ` · ${t('runningBalance')} ${money(after)}` : ''}`} right={<T fig>{e.direction === 'out' ? '−' : '+'}{money(e.amount)}</T>} />;
            })}
          </List>
        ) : null}
        <CalculationDetails />
        {deal.data ? <ResultSummary text={[
          `OrderFit · ${deal.data.public_ref}`,
          `${t('orderValue')}: ${money(deal.data.order_value_minor)}`,
          ...(tab === 'new' && fitted ? fitted.payments.map((p) => `${t(p.key === 'advance' ? 'advance' : p.key === 'milestone' ? 'milestone' : 'rest')} ${fitInput.formatBps(p.bps)}: ${money(p.amountMinor)} · ${day(p.date, true)}`) : []),
          `${t(tab === 'none' ? 'tabNoOrder' : tab === 'asis' ? 'tabAsIs' : 'tabNew')}: ${t(!s.safe ? 'unsafe' : s.conditional ? 'conditionalPill' : 'safe')}`,
          `${t('projectedLowest')}: ${money(s.lowest)}`,
          `${t('minReserve')}: ${money(s.reserve)}`,
          s.safe ? `${t('safetyMargin')}: ${money(s.headroom)}` : `${t('fundingGap')}: ${money(gapOf(s.headroom))}`,
          s.firstBreach ? `${t('firstShortfall')}: ${day(s.firstBreach, true)}` : null,
          config.dataMode === 'mock' ? t('demoData') : null,
        ].filter(Boolean).join('\n')} /> : null}
      </View>
    );
  }
}
