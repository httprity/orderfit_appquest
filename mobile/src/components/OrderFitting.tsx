import { ConsultButton } from "./ConsultButton";
import { useRouter } from 'expo-router';
import { useState, type ReactNode } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import Svg, { Line, Polyline } from 'react-native-svg';

import { policyLabel } from '@/components/AdvancePolicyPicker';
import type { ChartMarker } from '@/components/CashChart';
import { CashResult, ResultChart } from '@/components/CashResult';
import { Icon, type IconName } from '@/components/Icon';
import { Banner, Button, Card, List, Loading, Pill, Sheet, StopSlider, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import type { DealView, EvaluationResultV1, SeriesPoint } from '@/lib/api/generated-api';
import {
  approvalOf, canManagePolicy, canWrite, fitCurrent, fitInput, orderFittingAvailable, quoteFit, useAdvancePolicy, useEvaluateFitPlan, useFitOrder, useFitPreview,
  useRecommendedTerms, useRole, useSaveFitPlan, useSavedFitPlan,
  type FitAction, type FitOrigin, type FitResult, type FitSearch, type MissingInfo, type Recommendation,
} from '@/lib/api/hooks';
import { asciiDigits, formatDay, formatMoney } from '@/lib/format';
import { usePrefs, type StringKey } from '@/lib/i18n';

/* Screen-scoped layout values for the bento layout (no global styles). */
const R = { hero: 24, tile: 20 } as const;
const GAP = 12;
const fill = (text: string, values: Record<string, string>) => text.replace(/\{(\w+)\}/g, (_, key: string) => values[key] ?? '');
/** Two actions on the same payment (or two of the same customer change) cannot both apply. */
const conflictKey = (a: FitAction) => ('flowKey' in a ? `flow:${a.flowKey}` : a.kind);
const MISSING: Record<MissingInfo, StringKey> = { NO_RECEIVABLES: 'missingReceivables', NO_SUPPLIER_TERMS: 'missingSupplier', NO_PRODUCTION_PLAN: 'missingProduction', NO_WORK_MILESTONES: 'missingMilestones' };
const APPROVAL: Record<ReturnType<typeof approvalOf>, StringKey> = { customer: 'needsCustomer', supplier: 'needsSupplier', operations: 'needsOperations' };
const DEPENDENCY: Record<ReturnType<typeof approvalOf>, StringKey> = { customer: 'depCustomer', supplier: 'depSupplier', operations: 'depOperations' };
const ICON: Record<FitAction['kind'], IconName> = { collect_receivable: 'wallet', defer_supplier: 'clock', stage_production: 'bag', advance_earlier: 'cash', work_milestone: 'check' };
const pctText = (bps: number) => fitInput.formatBps(bps).replace('%', '');
/** Six slider stops across what the policy allows (whole percents). */
const sliderStops = (capBps: number) => [...new Set(Array.from({ length: 6 }, (_, i) => Math.round((capBps / 100) * i / 5)))].map(String);

type PlanKind = 'rec' | 'custom';

/**
 * State for the payment-terms screen. The saved business policy, the recommended scenario,
 * the custom advance, the custom fitting result and each plan's selected actions are kept
 * apart, so changing the custom percentage never changes the recommendation.
 */
export function useOrderFitting(dealId: string, deal: DealView | undefined, evaluation: EvaluationResultV1 | undefined) {
  const router = useRouter();
  const policy = useAdvancePolicy();
  const stored = policy.data;
  const rec = useRecommendedTerms(deal, evaluation, stored);
  const recEval = useEvaluateFitPlan(deal, evaluation);
  const customFit = useFitOrder(deal, evaluation);
  const customEval = useEvaluateFitPlan(deal, evaluation);
  const preview = useFitPreview(dealId);
  // Reopening from Order impact ("Edit fitted plan") restores the plan that was previewed.
  const restored = preview.preview;
  const [recSelected, setRecSelected] = useState<FitResult | null>(() => (restored?.origin.kind === 'rec' ? restored.result : null));
  const [percentText, setPercentText] = useState<string | null>(() => (restored?.origin.kind === 'custom' ? pctText(restored.result.advanceBps) : null));
  const [custom, setCustom] = useState<FitSearch | null>(() => (restored?.origin.kind === 'custom' ? restored.origin.search : null));
  const [customSelected, setCustomSelected] = useState<FitResult | null>(() => (restored?.origin.kind === 'custom' ? restored.result : null));

  const cap = stored ? fitInput.policyCapBps(stored.policy) : null;
  const recData: Recommendation | null = rec.data && fitCurrent(rec.data.before, deal, evaluation) ? rec.data : null;
  const recIds = new Set(recData?.candidates.map((a) => a.id));
  const recSelectionValid = !!recData && !!recSelected && recSelected.advanceBps === recData.advanceBps && fitCurrent(recSelected, deal, evaluation) && recSelected.actions.every((a) => recIds.has(a.id));
  const recShown = recData ? (recSelectionValid ? recSelected : recData.plan) : null;
  const percent = percentText ?? (recData ? pctText(recData.advanceBps) : '0');
  const pct = fitInput.parsePercent(asciiDigits(percent));
  const bps = pct.ok ? pct.bps : null;
  const overCap = bps !== null && cap !== null && bps > cap;
  const customCurrent = custom && bps === custom.advanceBps && !overCap && fitCurrent(custom.before, deal, evaluation) ? custom : null;
  const customShown = customCurrent ? (customSelected && fitCurrent(customSelected, deal, evaluation) ? customSelected : customCurrent.plan) : null;
  const stale = !!deal?.is_stale || !!evaluation?.is_stale;

  const goToCashCheck = (r: FitResult, origin: FitOrigin) => {
    preview.show(r, origin);
    if (router.canGoBack()) router.back(); else router.replace({ pathname: '/deals/[id]', params: { id: dealId } });
  };

  return {
    policy, stored, cap, rec, recData, recShown, recEval,
    percent, setPercent: (v: string) => setPercentText(asciiDigits(v)), pct, bps, overCap, custom, customCurrent, customShown, customFit, customEval, stale,
    /** The plan the sticky CTA previews: the custom plan when one is showing, otherwise the recommendation. */
    active: customShown ?? recShown,
    activeOrigin: (customShown && customCurrent ? { kind: 'custom', search: customCurrent } : { kind: 'rec' }) as FitOrigin,
    canFitCustom: bps !== null && !overCap && !stale && orderFittingAvailable && !!deal && !!evaluation && !!stored,
    runCustom: () => {
      if (bps === null || overCap) return;
      customEval.reset();
      customFit.mutate(bps, { onSuccess: (s) => { setCustom(s); setCustomSelected(s.plan); } });
    },
    backToRecommended: () => { setCustom(null); setCustomSelected(null); setPercentText(null); customFit.reset(); customEval.reset(); },
    toggle: (kind: PlanKind, action: FitAction) => {
      const search = kind === 'rec' ? recData : customCurrent;
      const shown = kind === 'rec' ? recShown : customShown;
      if (!search || !shown) return;
      const on = shown.actions.some((a) => a.id === action.id);
      const next = on ? shown.actions.filter((a) => a.id !== action.id) : [...shown.actions.filter((a) => conflictKey(a) !== conflictKey(action)), action];
      if (kind === 'rec') {
        recEval.mutate({ advanceBps: search.advanceBps, actions: next }, { onSuccess: setRecSelected });
      } else {
        customEval.mutate({ advanceBps: search.advanceBps, actions: next }, { onSuccess: setCustomSelected });
      }
    },
    goToCashCheck,
  };
}
export type Fitting = ReturnType<typeof useOrderFitting>;

/** One contextual primary action: preview the plan that is showing. */
export function FittingCta({ f }: { f: Fitting }) {
  const { t } = usePrefs();
  const busy = f.rec.isLoading || f.recEval.isPending || f.customEval.isPending;
  return <Button label={t('previewFitted')} trailingIcon="chevron" busy={busy} disabled={!f.active} onPress={() => f.active && f.goToCashCheck(f.active, f.activeOrigin)} />;
}

/** Collapsible section header; content renders only when open. */
export function Disclosure({ title, subtitle, children, initiallyOpen = false }: { title: string; subtitle?: string; children: ReactNode; initiallyOpen?: boolean }) {
  const { colors } = usePrefs();
  const [open, setOpen] = useState(initiallyOpen);
  return (
    <View style={{ gap: 10 }}>
      <Pressable accessibilityRole="button" aria-expanded={open} accessibilityState={{ expanded: open }} onPress={() => setOpen(!open)}
        style={({ pressed }) => ({ minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 4, borderRadius: 12, backgroundColor: pressed ? colors.accentSoft : 'transparent' })}>
        <View style={{ flex: 1 }}>
          <T style={{ color: colors.accentInk, fontFamily: fonts.textBold }}>{title}</T>
          {subtitle ? <T style={{ color: colors.muted, fontSize: 12 }}>{subtitle}</T> : null}
        </View>
        <View style={{ transform: [{ rotate: open ? '90deg' : '0deg' }] }}><Icon name="chevron" color={colors.accentInk} size={16} /></View>
      </Pressable>
      {open ? children : null}
    </View>
  );
}


export function OrderFitting({ f, deal, evaluation }: { f: Fitting; deal: DealView; evaluation: EvaluationResultV1 }) {
  const { t, lang, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const saved = useSavedFitPlan(deal.id);
  const save = useSaveFitPlan(deal, evaluation);
  const [saveFor, setSaveFor] = useState<FitResult | null>(null);
  const [detailsFor, setDetailsFor] = useState<PlanKind | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const currency = deal.currency;

  const money = (minor: string | null | undefined) => formatMoney(minor, currency);
  const day = (iso: string | null | undefined, year = false) => formatDay(iso, lang, year);
  const errorText = (error: unknown) => {
    if (!(error instanceof ApiError)) return t('errorGeneric');
    if (error.code === 'MISSING_FINANCIAL_DATA') return t('missingData');
    if (error.code === 'FITTING_UNAVAILABLE' || error.code === 'POLICY_UNAVAILABLE') return t('fitUnavailable');
    if (error.code === 'STALE_INPUTS') return t('stale');
    if (error.code === 'ABOVE_POLICY') return fill(t('aboveCap'), { pct: fitInput.formatBps(f.cap ?? 0) });
    return t('errorGeneric');
  };
  const settingsLink = canManagePolicy(role) ? <T style={{ color: colors.accentInk, fontFamily: fonts.textBold, fontSize: 13 }} onPress={() => router.push('/more/settings')}>{t('openPolicySettings')} ›</T> : null;

  return (
    <View style={{ gap: 14 }}>
      {!orderFittingAvailable ? <Banner tone="soft">{t('fitUnavailable')}</Banner> : null}
      {policyChip()}
      {savedProposal()}
      {f.stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      {f.rec.isLoading ? <Loading /> : f.rec.error ? <Banner tone="bad">{errorText(f.rec.error)}</Banner> : f.recData && f.recShown ? recommended(f.recData, f.recShown) : null}
      {f.stored ? customize() : null}
      {f.customCurrent && f.customShown ? customPlan(f.customCurrent, f.customShown) : null}
      {detailsSheet()}
      <Sheet open={!!saveFor} onClose={() => setSaveFor(null)} title={t('saveTitle')} closeLabel={t('cancel')} icon="receipt">
        <T style={{ color: colors.muted }}>{t('saveBody')}</T>
        {saveFor ? <List>{saveFor.actions.map((a, i) => <SummaryRow key={a.id} label={actionTitle(a, saveFor)} value={day(a.toDate, true)} last={i === saveFor.actions.length - 1} />)}</List> : null}
        {save.error ? <Banner tone="bad">{errorText(save.error)}</Banner> : null}
        <Button label={t('saveConfirm')} busy={save.isPending} disabled={!saveFor} onPress={() => saveFor && save.mutate({ kind: 'save', result: saveFor }, { onSuccess: () => setSaveFor(null) })} />
      </Sheet>
    </View>
  );

  /* ---------- 2. Business policy indicator ---------- */

  function policyChip() {
    if (f.policy.error) return <Banner tone="soft">{t('policyUnavailable')}</Banner>;
    if (!f.stored) return null;
    const unset = f.stored.policy.kind === 'unspecified';
    return (
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 }}>
        <Pill tone={unset ? 'warn' : 'neutral'}>{policyLabel(t, f.stored.policy)}</Pill>
        {canManagePolicy(role) ? <T style={{ color: colors.accentInk, fontFamily: fonts.textBold, fontSize: 12 }} onPress={() => router.push('/more/settings')}>{t(unset ? 'policySetNow' : 'policyChange')} ›</T> : null}
      </View>
    );
  }

  /* ---------- 3–4. Recommended terms and recommended fitting plan ---------- */

  function recommended(s: Recommendation, r: FitResult) {
    const advance = r.payments.find((p) => p.key === 'advance');
    return (
      <View style={{ gap: 12 }}>
        <View style={{ backgroundColor: colors.heroTo, borderRadius: R.hero, padding: 18, gap: 4 }}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
            <View style={{ flex: 1 }}>
              <T style={{ color: '#fff', fontFamily: fonts.textBold, fontSize: 14 }}>{t('recommendedTerms')}</T>
              <T style={{ color: '#fff', fontSize: 12 }}>{s.policy.kind === 'unspecified' ? t('recUnsetNote') : t('recSub')}</T>
            </View>
            <View style={{ alignItems: 'flex-end', flexShrink: 1 }}>
              <T style={{ color: '#fff', fontSize: 12 }}>{t('orderValue')}</T>
              <T fig numberOfLines={1} style={{ color: '#fff', fontFamily: fonts.figBold, fontSize: 13 }}>{money(deal.order_value_minor)}</T>
            </View>
          </View>
          <T fig style={{ color: '#fff', fontFamily: fonts.figXBold, fontSize: 44, lineHeight: 54 }}>{fitInput.formatBps(s.advanceBps)}</T>
          <T fig style={{ color: '#fff', fontFamily: fonts.figBold, fontSize: 16 }}>
            {advance ? `${t('advance')} ${money(advance.amountMinor)} · ${day(advance.date, true)}` : t(s.policy.kind === 'none' ? 'policyNone' : 'noAdvanceNeeded')}
          </T>
        </View>
        {s.termsAlone ? null : <T style={{ color: colors.muted, fontSize: 12 }}>{t('termsAloneLabel')}</T>}
        {metrics(s.before, true)}
        {schedule(r)}
        {consultation(r)}
        {s.state === 'safe_current' ? (
          <>
            <Pill tone="good">{t('stateSafe')}</Pill>
            <Button variant="outline" label={t('showDetails')} trailingIcon="receipt" onPress={() => setDetailsFor('rec')} />
          </>
        ) : (
          <View style={{ gap: 10 }}>
            <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('recPlanTitle')}</T>
            {plan('rec', s, r)}
          </View>
        )}
      </View>
    );
  }

  function consultation(r: FitResult) {
    const snapshot = [
      deal.public_ref + ' · ' + money(deal.order_value_minor),
      t('advancePct') + ' · ' + fitInput.formatBps(r.advanceBps),
      ...r.actions.map(a => actionTitle(a, r) + ' · ' + money(a.amountMinor) + ' · ' + day(a.toDate, true)),
      t(r.hard_feasible ? 'safe' : 'unsafe'),
      t('minCash') + ' · ' + money(r.lowest_balance_minor),
    ].join('\n');
    return <ConsultButton snapshot={snapshot} />;
  }

  function schedule(r: FitResult) {
    return (
      <Disclosure title={t('paymentSchedule')}>
        <List>{r.payments.map((p, i) => <SummaryRow key={p.key} label={`${t(p.key === 'advance' ? 'advance' : p.key === 'milestone' ? 'milestone' : 'rest')} ${fitInput.formatBps(p.bps)}`} value={`${money(p.amountMinor)} · ${day(p.date, true)}`} last={i === r.payments.length - 1} />)}</List>
        <T style={{ color: colors.muted, fontSize: 12 }}>{t('scheduleNote')}</T>
      </Disclosure>
    );
  }

  /* ---------- 6. Optional customization (collapsed) ---------- */

  function customize() {
    const cap = f.cap ?? 10000;
    const stops = sliderStops(cap);
    const quote = f.bps !== null ? quoteFit(deal.order_value_minor, f.bps) : null;
    const index = stops.indexOf(String(f.bps !== null && f.bps % 100 === 0 ? f.bps / 100 : -1));
    return (
      <Disclosure title={t('customTitle')} subtitle={t('customSub')} initiallyOpen={!!f.custom}>
        <View style={{ gap: 10 }}>
          {f.stored ? <Pill tone="neutral">{policyLabel(t, f.stored.policy)}</Pill> : null}
          {cap === 0 ? <Banner tone="soft">{t('noAdvanceLocked')}</Banner> : null}
          <View style={{ backgroundColor: colors.surface, borderRadius: R.hero, borderWidth: 1, borderColor: colors.line, padding: 16, gap: 4 }}>
            <T style={{ color: colors.muted, fontFamily: fonts.textSemi, fontSize: 12 }}>{t('advancePct')}</T>
            <View style={{ flexDirection: 'row', alignItems: 'flex-end' }}>
              <TextInput value={f.percent} onChangeText={f.setPercent} keyboardType="decimal-pad" accessibilityLabel={t('advancePct')} maxLength={6} selectTextOnFocus editable={cap > 0}
                style={{ color: colors.accentInk, fontFamily: fonts.figXBold, fontSize: 40, lineHeight: 48, padding: 0, width: Math.max(1, f.percent.length) * 26 + 6 }} />
              <T fig style={{ color: colors.accentInk, fontFamily: fonts.figBold, fontSize: 20, paddingBottom: 8, paddingLeft: 2 }}>%</T>
            </View>
            <T fig style={{ fontFamily: fonts.figBold }}>{t('advance')} {quote ? money(quote.advanceMinor) : '—'} · {t('rest')} {quote ? money(quote.remainingMinor) : '—'}</T>
          </View>
          {cap > 0 && stops.length > 1 ? <StopSlider stops={stops.map((v) => `${v}%`)} index={index} onChange={(i) => f.setPercent(stops[i])} /> : null}
          {!f.pct.ok ? <Banner tone="bad">{t('errPercent')}</Banner> : null}
          {f.overCap ? <Banner tone="bad">{fill(t('aboveCap'), { pct: fitInput.formatBps(cap) })}</Banner> : null}
          {f.overCap || cap === 0 ? settingsLink : null}
          {f.customFit.error ? <Banner tone="bad">{errorText(f.customFit.error)}</Banner> : null}
          {f.custom && !f.customCurrent && !f.customFit.isPending ? <Banner tone="soft">{fitCurrent(f.custom.before, deal, evaluation) ? t('inputsChanged') : t('staleFit')}</Banner> : null}
          <Button label={t('fitTitle')} busy={f.customFit.isPending} disabled={!f.canFitCustom} onPress={f.runCustom} />
        </View>
      </Disclosure>
    );
  }

  function customPlan(s: FitSearch, r: FitResult) {
    return (
      <View style={{ gap: 12, borderTopWidth: 1, borderColor: colors.line, paddingTop: 14 }}>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          <View style={{ gap: 2 }}>
            <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('customPlanTitle')}</T>
            <T fig style={{ color: colors.muted, fontSize: 12 }}>{fill(t('advanceFixed'), { pct: fitInput.formatBps(s.advanceBps) })}</T>
          </View>
          <Button variant="outline" label={t('backToRecommendedPlan')} onPress={f.backToRecommended} />
        </View>
        {metrics(s.before, false)}
        {consultation(r)}
        {s.state === 'safe_current' ? (
          <>
            <Pill tone="good">{t('stateSafe')}</Pill>
            <Button variant="outline" label={t('showDetails')} trailingIcon="receipt" onPress={() => setDetailsFor('custom')} />
          </>
        ) : plan('custom', s, r)}
      </View>
    );
  }

  /* ---------- shared pieces ---------- */

  function tile(label: string, value: string, opts: { tone?: 'bad' | 'good' | 'plain'; sub?: string; wide?: boolean; size?: number; chart?: ReactNode } = {}) {
    const tone = opts.tone ?? 'plain';
    const bg = tone === 'bad' ? colors.redSoft : tone === 'good' ? colors.greenSoft : colors.surface;
    const ink = tone === 'bad' ? colors.redInk : tone === 'good' ? colors.green : colors.ink;
    return (
      <View key={label} style={{ flexBasis: opts.wide ? '100%' : '46%', flexGrow: 1, minWidth: 0, backgroundColor: bg, borderRadius: R.tile, padding: 16, gap: 4, borderWidth: tone === 'plain' ? 1 : 0, borderColor: colors.line }}>
        <T style={{ color: tone === 'plain' ? colors.muted : ink, fontFamily: fonts.textSemi, fontSize: 12 }}>{label}</T>
        <BigNumber text={value} size={opts.size ?? 26} color={ink} />
        {opts.sub ? <T style={{ color: tone === 'plain' ? colors.muted : ink, fontSize: 12 }}>{opts.sub}</T> : null}
        {opts.chart}
      </View>
    );
  }

  /** Metrics for one scenario (the advance with no actions). Compact: gap or headroom, lowest, reserve. */
  function metrics(before: FitResult, compact: boolean) {
    const lowest = tile(t('currentLowest'), money(before.lowest_balance_minor), { sub: day(before.lowest_date), chart: <Spark points={before.series.points} /> });
    const reserve = tile(t('minReserve'), money(before.reserve_minor));
    const tiles = before.hard_feasible
      ? [tile(t('reserveHeadroom'), money(before.lowest_headroom_minor), { tone: 'good', wide: true, size: compact ? 32 : 40 }), lowest, reserve]
      : [
        tile(t('fundingGap'), money(before.funding_gap_minor), {
          tone: 'bad', wide: true, size: compact ? 32 : 40,
          sub: before.funding_needed?.byDate ? fill(t('resolveBy'), { date: day(before.funding_needed.byDate, true) }) : t('openingBelow'),
        }),
        lowest, reserve,
        ...(compact ? [] : [
          tile(t('shortageStarts'), day(before.first_breach_date), { sub: t('arrangeBefore') }),
          tile(t('daysBelowReserve'), fill(t('daysCount'), { days: String(before.days_below_reserve) }), {
            sub: before.recovered_date ? fill(t('recoversOn'), { date: day(before.recovered_date) }) : fill(t('notRecovered'), { date: day(before.horizon_end) }),
          }),
        ]),
      ];
    return <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: GAP }}>{tiles}</View>;
  }

  /** Recommended actions, collapsed alternatives, the fitted result and its actions. */
  function plan(kind: PlanKind, s: FitSearch, r: FitResult) {
    const evaluating = kind === 'rec' ? f.recEval : f.customEval;
    const recommendedIds = new Set(s.plan.actions.map((a) => a.id));
    const others = s.candidates.filter((a) => !recommendedIds.has(a.id));
    return (
      <View style={{ gap: 12 }}>
        {s.state === 'unresolved' && s.plan.actions.length ? <T style={{ color: colors.muted, fontSize: 12 }}>{t('partialActions')}</T> : null}
        {s.plan.actions.map((a) => actionCard(kind, a, r, evaluating.isPending))}
        {others.length ? <Disclosure title={fill(t('otherSolutions'), { n: String(others.length) })}><View style={{ gap: 10 }}>{others.map((a) => actionCard(kind, a, r, evaluating.isPending))}</View></Disclosure> : null}
        {evaluating.error ? <Banner tone="bad">{errorText(evaluating.error)}</Banner> : null}
        {resultCard(s, r)}

        <View style={{ gap: 8 }}>
          <Button variant="outline" label={t('showDetails')} trailingIcon="receipt" onPress={() => setDetailsFor(kind)} />
          {canWrite(role) && deal.allowed_actions.includes('whatif') && r.actions.length ? <Button variant="outline" label={t('savePlan')} onPress={() => { save.reset(); setSaveFor(r); }} /> : null}
        </View>
      </View>
    );
  }

  function flowOf(r: FitResult, key: string) {
    return r.flows.find((fl) => fl.key === key || fl.key === `${key}-moved`);
  }

  function actionTitle(a: FitAction, r: FitResult) {
    const fl = 'flowKey' in a ? flowOf(r, a.flowKey) : undefined;
    const who = fl?.counterparty ?? fl?.label ?? '—';
    switch (a.kind) {
      case 'collect_receivable': return fill(t('actCollect'), { ref: fl?.invoiceRef ?? '—', who });
      case 'defer_supplier': return fill(t('actDefer'), { who, amount: money(a.amountMinor) });
      case 'stage_production': return fill(t('actStage'), { amount: money(a.amountMinor) });
      case 'advance_earlier': return t('actEarlier');
      case 'work_milestone': return t('actMilestone');
    }
  }

  function shortTitle(a: FitAction, r: FitResult) {
    const fl = 'flowKey' in a ? flowOf(r, a.flowKey) : undefined;
    switch (a.kind) {
      case 'collect_receivable': return fill(t('shortCollect'), { who: fl?.counterparty ?? fl?.label ?? '—' });
      case 'defer_supplier': return t('shortDefer');
      case 'stage_production': return t('shortStage');
      case 'advance_earlier': return t('shortEarlier');
      case 'work_milestone': return t('shortMilestone');
    }
  }

  function deadline(a: FitAction) {
    return fill(t(a.kind === 'collect_receivable' ? 'byCollect' : a.kind === 'defer_supplier' || a.kind === 'stage_production' ? 'byMove' : 'byReceive'), { date: day(a.toDate, true) });
  }

  function actionReason(a: FitAction) {
    const base = { from: day(a.fromDate, true), to: day(a.toDate, true), amount: money(a.amountMinor) };
    switch (a.kind) {
      case 'collect_receivable': return fill(t('actCollectWhy'), base);
      case 'defer_supplier': return fill(t('actDeferWhy'), { ...base, total: money(a.totalMinor) });
      case 'stage_production': return fill(t('actStageWhy'), { ...base, total: money(a.totalMinor), delivery: day(a.deliveryDate, true) });
      case 'advance_earlier': return fill(t('actEarlierWhy'), base);
      case 'work_milestone': return fill(t('actMilestoneWhy'), { ...base, pct: fitInput.formatBps(a.bps) });
    }
  }

  function actionCard(kind: PlanKind, a: FitAction, r: FitResult, busy: boolean) {
    // Show the parameters actually applied when selected (they may be tightened in combination).
    const applied = r.actions.find((x) => x.id === a.id) ?? a;
    const on = r.actions.some((x) => x.id === a.id);
    const key = `${kind}:${a.id}`;
    const open = expanded === key;
    const amount = money(applied.amountMinor);
    return (
      <View key={key} style={{ backgroundColor: colors.surface, borderRadius: R.tile, borderWidth: on ? 2 : 1, borderColor: on ? colors.accent : colors.line, padding: 14, gap: 8 }}>
        <Pressable accessibilityRole="checkbox" aria-checked={on} accessibilityState={{ checked: on, busy }} accessibilityLabel={`${shortTitle(applied, r)} ${amount}`} disabled={busy} onPress={() => f.toggle(kind, applied)}
          style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
          <View style={{ width: 42, height: 42, borderRadius: 14, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.accentSoft }}>
            <Icon name={ICON[applied.kind]} color={colors.accentInk} size={20} />
          </View>
          <View style={{ flex: 1, minWidth: 0 }}>
            <BigNumber text={amount} size={26} color={colors.ink} />
            <T style={{ fontFamily: fonts.textBold }}>{shortTitle(applied, r)}</T>
            <T style={{ color: colors.muted, fontSize: 12 }}>{deadline(applied)}</T>
          </View>
          <View style={{ width: 26, height: 26, borderRadius: 8, borderWidth: 1.5, borderColor: colors.accent, alignItems: 'center', justifyContent: 'center', backgroundColor: on ? colors.accent : 'transparent' }}>
            {on ? <Icon name="check" color={colors.onAccent} size={16} /> : null}
          </View>
        </Pressable>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
          <Pill tone="warn">{t(APPROVAL[approvalOf(applied)])}</Pill>
          <Pressable accessibilityRole="button" aria-expanded={open} accessibilityState={{ expanded: open }} onPress={() => setExpanded(open ? null : key)} style={{ minHeight: 48, justifyContent: 'center', paddingHorizontal: 6, marginLeft: 'auto' }}>
            <T style={{ color: colors.accentInk, fontFamily: fonts.textBold, fontSize: 12 }}>{t('actionDetails')} {open ? '▴' : '▾'}</T>
          </Pressable>
        </View>
        {open ? (
          <View style={{ gap: 4, borderTopWidth: 1, borderColor: colors.lineSoft, paddingTop: 8 }}>
            <T style={{ fontFamily: fonts.textSemi, fontSize: 13 }}>{actionTitle(applied, r)}</T>
            <T style={{ color: colors.muted, fontSize: 13 }}>{actionReason(applied)}</T>
          </View>
        ) : null}
      </View>
    );
  }

  function resultCard(s: FitSearch, r: FitResult) {
    const conditional = r.state === 'conditional';
    const safe = r.hard_feasible;
    const bg = r.state === 'safe_current' ? colors.greenSoft : conditional ? colors.accentSoft : colors.redSoft;
    const ink = r.state === 'safe_current' ? colors.green : conditional ? colors.accentInk : colors.redInk;
    const deps = [...new Set(r.actions.map((a) => t(DEPENDENCY[approvalOf(a)])))];
    const status = safe ? (conditional ? t('conditionalPill') : t('stateSafe')) : t(s.state === 'unresolved' ? 'stateNone' : 'unsafe');
    return (
      <View style={{ backgroundColor: bg, borderRadius: R.hero, padding: 18, gap: 10 }}>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          <T style={{ color: ink, fontFamily: fonts.textSemi, fontSize: 13, flexShrink: 1 }}>{t(r.actions.length ? 'afterFitting' : 'minCash')}</T>
          <Pill tone={safe ? (conditional ? 'warn' : 'good') : 'bad'}>{status}</Pill>
        </View>
        <BigNumber text={money(r.lowest_balance_minor)} size={40} color={ink} />
        <Spark points={r.series.points} tall stroke={ink} />
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 16 }}>
          <T fig style={{ color: ink, fontSize: 13 }}>{t('reserveLabel')} {money(r.reserve_minor)}</T>
          <T fig style={{ color: ink, fontSize: 13 }}>{fill(t('advanceFixed'), { pct: fitInput.formatBps(r.advanceBps) })}</T>
        </View>
        {conditional ? <T style={{ color: ink, fontSize: 12 }}>{t('stateConditionalSub')} {deps.length ? fill(t('dependsOn'), { list: deps.join(' · ') }) : ''}</T> : null}
        {r.funding_needed?.amountMinor ? <Banner tone="bad">{fill(t('fundingNeeded'), { amount: money(r.funding_needed.amountMinor), date: day(r.funding_needed.byDate, true) })}</Banner> : null}
        {r.opening_below_reserve ? <Banner tone="warn">{t('openingBelow')}</Banner> : null}
        {s.state === 'unresolved' && s.missing.length ? <T style={{ color: ink, fontSize: 12 }}>{t('missingTitle')} {s.missing.map((m) => t(MISSING[m])).join(' · ')}</T> : null}
      </View>
    );
  }

  /* ---------- progressive disclosure: full calculation for one plan ---------- */

  function detailsSheet() {
    const s = detailsFor === 'rec' ? f.recData : detailsFor === 'custom' ? f.customCurrent : null;
    const r = detailsFor === 'rec' ? f.recShown : detailsFor === 'custom' ? f.customShown : null;
    if (!s || !r) return null;
    const before = s.before;
    const dates = new Set(r.series.points.map((p) => p.date));
    const markers: ChartMarker[] = r.flows.filter((fl) => dates.has(fl.date)).map((fl) => ({ date: fl.date, tone: fl.direction }));
    const rows: [string, string][] = [
      [t('currentLowest'), `${money(before.lowest_balance_minor)} · ${day(before.lowest_date, true)}`],
      [t('minReserve'), money(before.reserve_minor)],
      [t('fundingGap'), money(before.funding_gap_minor)],
      ...(before.first_breach_date ? [[t('shortageStarts'), day(before.first_breach_date, true)] as [string, string]] : []),
      ...(before.first_negative_date ? [[t('firstNegative'), day(before.first_negative_date, true)] as [string, string]] : []),
      ...(before.days_below_reserve ? [[t('daysBelowReserve'), `${fill(t('daysCount'), { days: String(before.days_below_reserve) })} · ${before.recovered_date ? fill(t('recoversOn'), { date: day(before.recovered_date, true) }) : fill(t('notRecovered'), { date: day(before.horizon_end, true) })}`] as [string, string]] : []),
    ];
    return (
      <Sheet open onClose={() => setDetailsFor(null)} title={`${t('showDetails')} · ${t(detailsFor === 'rec' ? 'recommendedTerms' : 'customPlanTitle')}`} closeLabel={t('gotIt')} icon="receipt">
        <T fig style={{ color: colors.muted, fontSize: 12 }}>{fill(t('advanceFixed'), { pct: fitInput.formatBps(r.advanceBps) })}</T>
        <CashResult minimum={r.lowest_balance_minor} firstBreach={r.first_breach_date} unsafe={!r.hard_feasible} currency={currency}>
          <ResultChart points={r.series.points} firstBreach={r.first_breach_date} unsafe={!r.hard_feasible} minimum={r.lowest_balance_minor} currency={currency} markers={markers} showBaseline />
        </CashResult>
        <T style={{ fontFamily: fonts.textBold }}>{t('termsAloneLabel')}</T>
        <List>{rows.map(([label, value], i) => <SummaryRow key={label} label={label} value={value} last={i === rows.length - 1} />)}</List>
        {!before.hard_feasible ? <T style={{ color: colors.muted, fontSize: 12 }}>{t('fundingGapNote')}</T> : null}
        {before.causes.length ? (
          <View style={{ gap: 4 }}>
            <T style={{ fontFamily: fonts.textBold }}>{t('mainCosts')}</T>
            {before.causes.map((c) => <T key={c.key} fig>{c.label ?? t('outflow')} · −{money(c.amountMinor)} · {day(c.date, true)}</T>)}
          </View>
        ) : null}
        <T style={{ fontFamily: fonts.textBold }}>{t('paymentSchedule')}</T>
        <List>{r.payments.map((p, i) => <SummaryRow key={p.key} label={`${t(p.key === 'advance' ? 'advance' : p.key === 'milestone' ? 'milestone' : 'rest')} ${fitInput.formatBps(p.bps)}`} value={`${money(p.amountMinor)} · ${day(p.date, true)}`} last={i === r.payments.length - 1} />)}</List>
        {r.baseline_first_breach_date ? <Banner tone="warn">{fill(t('baselineBelow'), { date: day(r.baseline_first_breach_date, true) })}</Banner> : null}
        {r.beyond_coverage ? <Banner tone="warn">{fill(t('beyondCoverage'), { date: day(r.coverage_through, true) })}</Banner> : null}
        {s.missing.length ? <T style={{ color: colors.muted, fontSize: 12 }}>{t('missingTitle')} {s.missing.map((m) => t(MISSING[m])).join(' · ')}</T> : null}
        {s.candidates.length ? <T style={{ color: colors.muted, fontSize: 12 }}>{t('demoData')} · {t('demoOpenItems')}</T> : null}
      </Sheet>
    );
  }

  function savedProposal() {
    const value = saved.data;
    if (!value) return null;
    const ok = fitCurrent(value, deal, evaluation);
    return (
      <Card tone="soft" style={{ gap: 8, borderRadius: R.tile }}>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 6 }}>
          <T style={{ fontFamily: fonts.textBold, flex: 1 }}>{t('savedPlan')} · {fitInput.formatBps(value.advanceBps)}</T>
          <Pill tone={ok ? value.hard_feasible ? 'good' : 'bad' : 'warn'}>{ok ? t(value.hard_feasible ? 'safe' : 'unsafe') : t('stale')}</Pill>
        </View>
        {value.actions.map((a) => <T key={a.id} fig>{money(a.amountMinor)} · {day(a.fromDate)} → {day(a.toDate)}</T>)}
        {ok ? <Button variant="outline" label={t('previewFitted')} onPress={() => f.goToCashCheck(value, { kind: 'saved' })} /> : null}
        {canWrite(role) ? <Button variant="outline" tone="danger" label={t('removeSaved')} busy={save.isPending} onPress={() => save.mutate({ kind: 'remove' })} /> : null}
      </Card>
    );
  }
}

/**
 * Large figure that shrinks to the width it is given, so long ৳ amounts never clip on 320px
 * screens. Presentation only: the text is an engine value already formatted.
 */
export function BigNumber({ text, size, color }: { text: string; size: number; color: string }) {
  const [width, setWidth] = useState(0);
  const fitted = width ? Math.max(16, Math.min(size, Math.floor(width / (text.length * 0.64)))) : size;
  return (
    <View onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={{ alignSelf: 'stretch' }}>
      <T fig numberOfLines={1} style={{ color, fontFamily: fonts.figXBold, fontSize: fitted, lineHeight: Math.round(fitted * 1.25), letterSpacing: -0.5 }}>{text}</T>
    </View>
  );
}

/** Compact cash line with the reserve. Number() places pixels only; values come from the engine. */
function Spark({ points, tall = false, stroke }: { points: readonly SeriesPoint[]; tall?: boolean; stroke?: string }) {
  const { colors } = usePrefs();
  if (points.length < 2) return null;
  const W = 120;
  const H = tall ? 44 : 30;
  const values = points.map((p) => Number(p.candidate_trough_minor));
  const reserve = Number(points[0].reserve_minor);
  const lo = Math.min(...values, reserve);
  const span = Math.max(...values, reserve) - lo || 1;
  const y = (v: number) => 2 + (1 - (v - lo) / span) * (H - 4);
  const line = values.map((v, i) => `${((i / (values.length - 1)) * W).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  return (
    <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Svg width="100%" height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
        <Line x1={0} x2={W} y1={y(reserve)} y2={y(reserve)} stroke={colors.reserve} strokeWidth={1} strokeDasharray="3 3" />
        <Polyline points={line} fill="none" stroke={stroke ?? colors.accent} strokeWidth={1.8} strokeLinejoin="round" />
      </Svg>
    </View>
  );
}
