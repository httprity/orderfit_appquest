import { useQuery } from '@tanstack/react-query';
import { Redirect, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Pressable, View } from 'react-native';

import { ConsultButton } from '@/components/ConsultButton';
import { StandaloneOrderDraft } from '@/components/StandaloneOrderDraft';
import { Banner, Button, Card, Heading, List, Loading, Row, Screen, StickyBar, SummaryRow, T } from '@/components/ui';
import { validDate } from '@/components/OrderTermsFields';
import { fonts } from '@/constants/theme';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { previewOrderFit, type FitResponse } from '@/lib/api/fit';
import {
  canApprove, canWrite, cashDifference, fitInput, previewMockPaymentPlan, useAcceptOrder, useAdvancePolicy,
  useBusinessId, useDeal, useEvaluation, useFitPreview, useMobileEvaluation, useMobileSeries, useRecommendedTerms,
  useRole, useSeries, useStandaloneOrderReview, type FitResult,
} from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import type { MobileEvaluationView } from '@/lib/api/orderfit';
import type { SeriesPoint } from '@/lib/api/screen-types';
import { config } from '@/lib/config';
import { formatDay, formatMoney } from '@/lib/format';
import { LightSurface, usePrefs } from '@/lib/i18n';
import { approvalChecks, currentFit, decisionVerdict, fitKey, type DecisionVerdict, type PaymentDraft } from '@/lib/order-decision';
import { AskOrderFitScreen } from './AskOrderFitScreen';
import { Assessment, DateSheet, Metric, Pair, Payments, PercentageControl, PlanResultCard, type Plan } from './DecisionControls';
import { FinancialDetailsScreen, type ForecastPoint } from './FinancialDetailsScreen';
import { useDecisionState } from './DecisionState';

type Step = 'entry' | 'plan' | 'details' | 'review' | 'ask' | 'success';
type Order = { customer: string; value?: string | null; delivery?: string | null; currency?: string };

function useOrderDecisionRoutes() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  return {
    id,
    push: (step: Step, reviewed?: string) => router.push({ pathname: '/deals/[id]/decision', params: { id, step, reviewed } }),
    workflow: (adopt?: boolean, fitted?: boolean) => router.push({ pathname: '/deals/[id]/workflow', params: { id, adopt: adopt ? '1' : undefined, fitted: fitted ? '1' : undefined } }),
    negotiate: () => router.push({ pathname: '/deals/[id]/negotiate', params: { id } }),
    report: (evaluationId: string) => router.push({ pathname: '/plan/pay', params: { evaluationId } }),
  };
}

export function OrderDecision({ step }: { step: Step }) {
  return <LightSurface>{step === 'success' ? <SuccessScreen /> : config.dataMode === 'mock' ? <MockDecision step={step} /> : <LiveDecision step={step} />}</LightSurface>;
}

function useDebouncedFitKey(key: string | null) {
  const [ready, setReady] = useState<string | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => setReady(key), 350);
    return () => clearTimeout(timer);
  }, [key]);
  return ready === key;
}

function livePlan(summary: MobileEvaluationView['summary'] | FitResponse['result'], points?: readonly SeriesPoint[]): Plan | undefined {
  const figures = summary?.current_plan;
  if (!figures || summary?.verdict !== 'final') return;
  return {
    cash: figures.headline.reserve_protected && figures.financial_risk === 'safe', policy: figures.policy_compliant,
    lowest: figures.headline.lowest_cash_minor, gap: figures.headline.extra_cash_needed_minor, margin: figures.headline.above_reserve_minor,
    firstShortfall: figures.headline.first_shortfall_date, advance: figures.advance_minor, advanceDate: figures.advance_date,
    remaining: figures.remaining_minor, remainingDate: figures.remaining_date, bps: figures.advance_bps,
    reserve: points?.[0]?.reserve_minor, points,
  };
}

function mockPlan(fit: FitResult, policy?: boolean): Plan {
  return {
    cash: fit.hard_feasible, policy, lowest: fit.lowest_balance_minor, gap: fit.funding_gap_minor, margin: fit.lowest_headroom_minor,
    firstShortfall: fit.first_breach_date, advance: fit.payments.find((line) => line.key === 'advance')?.amountMinor ?? '0',
    advanceDate: fit.payments.find((line) => line.key === 'advance')?.date,
    remaining: fit.payments.find((line) => line.key === 'remaining')?.amountMinor ?? '0',
    remainingDate: fit.payments.find((line) => line.key === 'remaining')?.date,
    bps: fit.advanceBps, reserve: fit.reserve_minor, points: fit.series.points,
  };
}

function LiveDecision({ step }: { step: Step }) {
  const routes = useOrderDecisionRoutes();
  const router = useRouter();
  const { reviewed } = useLocalSearchParams<{ reviewed?: string }>();
  const { t } = usePrefs();
  const role = useRole();
  const business = useBusinessId();
  const names = useCustomerNames();
  const decision = useDecisionState();
  const review = useStandaloneOrderReview(routes.id);
  const record = review.data;
  const order = record?.order;
  const evaluation = useMobileEvaluation(record?.confirmed_snapshot ? record.latest_evaluation_id : null);
  const ev = evaluation.data;
  const accept = useAcceptOrder(routes.id);
  const acceptKey = useRef<{ id: string; key: string } | null>(null);
  const headlineScenario = ev?.summary?.current_plan?.headline.scenario;
  const series = useMobileSeries(ev?.id, 'accept_as_is', headlineScenario ?? 'base');
  const saved = livePlan(ev?.summary, series.data?.points);
  const verdict = ev?.summary?.verdict === 'final' ? decisionVerdict(ev.summary.status) : null;
  const scope = JSON.stringify([business, routes.id, ev?.id, ev?.snapshot_id, record?.input_version, record?.financial_revision, role]);
  const valid = !!record && !!order && !!ev && !record.is_stale && !ev.is_stale &&
    ev.id === order.live_evaluation_id && ev.snapshot_id === record.confirmed_snapshot?.snapshot_id &&
    ev.input_version === record.input_version && ev.financial_revision === record.financial_revision;
  const editable = valid && canWrite(role) && !!order?.payment_terms;
  const full = step === 'entry' && verdict === 'adjust';
  const onPlan = step === 'plan' || full;
  const home = order?.customer_id ? names[order.customer_id] : undefined;
  const info: Order = { customer: home ?? 'Customer', value: order?.order_value_minor, delivery: order?.delivery_date, currency: order?.currency };
  const minimum = useQuery({
    queryKey: ['decision-minimum', scope],
    enabled: editable && (full || step === 'entry' && verdict === 'risk'),
    queryFn: () => previewOrderFit(business, record!, { mode: 'minimum_advance' }),
    staleTime: Infinity,
    retry: false,
  });
  const recommended = full ? minimum.data?.result?.current_plan : undefined;
  const recommendedBps = full ? recommended?.advance_bps ?? minimum.data?.minimum_advance?.within_policy_display_bps ??
    minimum.data?.minimum_advance?.financial_display_bps : undefined;
  const baseline: PaymentDraft | undefined = saved ? {
    bps: recommendedBps ?? saved.bps ?? 0,
    exactAdvanceMinor: recommended && recommendedBps != null && recommended.advance_bps == null ? recommended.advance_minor
      : !full && saved.bps == null ? saved.advance : undefined,
    advanceDate: recommended?.advance_date ?? saved.advanceDate ?? '',
    remainingDate: recommended?.remaining_date ?? saved.remainingDate ?? '',
  } : undefined;
  const edited = decision.draft?.context === scope ? decision.draft.terms : undefined;
  const draft = edited ?? (onPlan && (!full || minimum.isFetched) ? baseline : undefined);
  const fullyPrepaid = draft?.exactAdvanceMinor != null
    ? draft.exactAdvanceMinor === order?.order_value_minor : draft?.bps === 10000;
  const key = draft && (validDate(draft.remainingDate) || fullyPrepaid && !draft.remainingDate) &&
    (!draft.advanceDate || validDate(draft.advanceDate)) ? fitKey(scope, draft) : null;
  const ready = useDebouncedFitKey(key);
  const fit = useQuery({
    queryKey: ['decision-fit', key],
    enabled: editable && key !== null && ready,
    staleTime: Infinity,
    retry: false,
    queryFn: async () => ({ key: key!, value: await previewOrderFit(business, record!, {
      mode: 'preview', include_series: true,
      advance: {
        ...(draft!.exactAdvanceMinor == null ? { bps: draft!.bps } : { amount_minor: Number(draft!.exactAdvanceMinor) }),
        ...(draft!.advanceDate && (draft!.bps > 0 || draft!.exactAdvanceMinor && draft!.exactAdvanceMinor !== '0') ? { date: draft!.advanceDate } : {}),
      },
      ...(draft!.remainingDate ? { remaining: { date: draft!.remainingDate } } : {}),
    }) }),
  });
  const response = currentFit(key, fit.data);
  const fittedPoints: ForecastPoint[] | undefined = response && headlineScenario ? response.series[headlineScenario]?.map((point) => {
    const original = series.data?.points.find((p) => p.date === point.date);
    return {
      date: point.date, candidate_trough_minor: point.trough_minor, candidate_close_minor: point.close_minor,
      baseline_trough_minor: original?.baseline_trough_minor, baseline_close_minor: original?.baseline_close_minor,
      reserve_minor: point.reserve_minor, effective_floor_minor: point.floor_minor,
    };
  }) : undefined;
  const proposed = livePlan(response?.result);

  if (review.isPending || (record?.latest_evaluation_id && record.confirmed_snapshot && evaluation.isPending)) {
    return <Screen title="Order details" back><Loading /></Screen>;
  }
  if (step === 'entry' && (!valid || !verdict || !saved)) return <StandaloneOrderDraft id={routes.id} />;
  if (!valid || !ev || !record || !saved || !verdict) {
    return <Screen title="Order details" back><Banner tone="warn">Review the order inputs and run a fresh assessment.</Banner>
      <Button label="Open order workflow" onPress={() => routes.workflow()} />
    </Screen>;
  }

  const asks = editable ? () => routes.push('ask') : undefined;
  const details = () => routes.push('details');
  const startEdit = () => routes.push('plan');
  const other = editable ? () => routes.workflow() : undefined;
  const baselineSummary = ev.baseline.find((item) => item.scenario === headlineScenario);
  const without = baselineSummary ? {
    lowest: baselineSummary.lowest_balance_minor, cash: !baselineSummary.first_reserve_shortfall_date && baselineSummary.hard_feasible,
  } : undefined;
  const asOf = record.confirmed_snapshot?.forecast_reference_date ?? record.forecast_reference_date;
  const sameHorizon = fittedPoints?.length && saved.points?.length &&
    fittedPoints[0].date === saved.points[0].date && fittedPoints.at(-1)?.date === saved.points.at(-1)?.date;

  if (step === 'ask' && editable) return <AskOrderFitScreen business={business} review={record} customer={info.customer} draft={!!edited} />;
  if (step === 'details') return <FinancialDetailsScreen order={info} saved={saved} plan={edited ? proposed : saved} draft={edited}
    points={edited ? fittedPoints : saved.points} savedPoints={saved.points}
    without={edited && !sameHorizon ? undefined : without} verdict={verdict} checkedAt={asOf} error={fit.isError}
    calculation={() => routes.workflow()} report={() => routes.report(ev.id)} />;
  if (step === 'review') {
    const blockedByServer = accept.error instanceof ApiError && [403, 404, 409, 422].includes(accept.error.status);
    const fresh = ev.id === reviewed && !blockedByServer;
    const checks = approvalChecks(fresh && saved.cash, fresh && saved.policy === true, canApprove(role));
    return <ReviewScreen order={info} plan={saved} verdict={verdict} checks={checks}
      extraBlock={!fresh ? 'The reviewed assessment is unavailable or has changed. Open the order again.' : !ev.summary?.current_plan?.eligible_to_accept ? 'The saved assessment has additional acceptance requirements.' : undefined}
      error={accept.error ? (accept.error instanceof ApiError && accept.error.status === 409 ? t('conflict') : t('errorGeneric')) : undefined}
      busy={accept.isPending} change={editable ? startEdit : undefined} confirmLabel={t('acceptOrder')} disclosure={t('acceptOrderExplain')}
      confirm={() => {
        if (!checks.allowed || !ev.summary?.current_plan?.eligible_to_accept || accept.isPending) return;
        if (acceptKey.current?.id !== ev.id) acceptKey.current = { id: ev.id, key: newIdempotencyKey() };
        accept.mutate({ evaluationId: ev.id, key: acceptKey.current.key }, { onSuccess: () => {
          decision.setDraft(undefined);
          decision.setProposal(undefined);
          decision.setReceipt({ customer: info.customer, advance: formatMoney(saved.advance, info.currency), remaining: formatMoney(saved.remaining, info.currency) });
          router.replace({ pathname: '/deals/[id]/decision', params: { id: routes.id, step: 'success' } });
        } });
      }} />;
  }
  if (onPlan && editable && baseline) {
    const reviewPlan = proposed && response?.result?.current_plan;
    return <PlanScreen order={info} verdict={verdict} saved={saved} full={full} baseline={baseline} draft={draft}
      checked={proposed} checking={full && minimum.isPending || (key !== null && !response && !fit.isError)}
      error={fit.isError || (response !== undefined && !proposed)} recommended={recommendedBps != null}
      maxBps={response?.policy.max_advance_bps ?? minimum.data?.policy.max_advance_bps}
      update={(terms) => decision.setDraft({ context: scope, terms })} editDates ask={asks} details={details} other={other}
      missingRemaining={!!draft && !draft.remainingDate && !fullyPrepaid}
      retry={() => void fit.refetch()} review={reviewPlan ? () => {
        decision.setProposal({ evaluationId: ev.id, advanceMinor: reviewPlan.advance_minor, bps: reviewPlan.advance_bps,
          advanceDate: reviewPlan.advance_date ?? '', remainingDate: reviewPlan.remaining_date ?? '' });
        routes.workflow(true);
      } : undefined} />;
  }
  return <EntryScreen order={info} verdict={verdict} saved={saved} draft={edited} details={details}
    edit={editable ? startEdit : undefined} ask={asks} other={other} workflow={() => routes.workflow()}
    noSolution={minimum.data?.minimum_advance?.status === 'proven_infeasible'}
    review={verdict === 'safe' ? () => routes.push('review', ev.id) : undefined} reviewLabel={t('acceptOrder')} />;
}

function MockDecision({ step }: { step: Step }) {
  const routes = useOrderDecisionRoutes();
  const router = useRouter();
  const { reviewed } = useLocalSearchParams<{ reviewed?: string }>();
  const { t } = usePrefs();
  const business = useBusinessId();
  const names = useCustomerNames();
  const role = useRole();
  const dealQuery = useDeal(routes.id);
  const deal = dealQuery.data;
  const evaluation = useEvaluation(deal?.live_evaluation_id, routes.id);
  const ev = evaluation.data;
  const series = useSeries(ev?.id, 'as_is');
  const policy = useAdvancePolicy();
  const recommendation = useRecommendedTerms(deal, ev, policy.data);
  const preview = useFitPreview(routes.id);
  const state = useDecisionState();
  const verdict = decisionVerdict(ev?.decision);
  const valid = Boolean(deal && ev && !deal.is_stale && !ev.is_stale && deal.live_evaluation_id === ev.id);
  const editable = valid && canWrite(role);
  const scope = JSON.stringify([business, deal?.id, ev?.id, deal?.version, role, policy.data?.version]);
  const edited = state.draft?.context === scope ? state.draft.terms : undefined;
  const cap = policy.data ? fitInput.policyCapBps(policy.data.policy) : undefined;
  const draftBps = recommendation.data?.termsAlone ? recommendation.data.advanceBps : undefined;
  const full = step === 'entry' && verdict === 'adjust';
  const onPlan = step === 'plan' || full;
  const bps = edited?.bps ?? (full ? draftBps ?? 0 : 0);
  const savedFit = useQuery({
    queryKey: ['decision-mock-saved', scope],
    enabled: valid,
    queryFn: () => previewMockPaymentPlan(deal!, ev!, 0),
    staleTime: Infinity,
    retry: false,
  });
  const key = fitKey(scope, { bps, advanceDate: '', remainingDate: '' });
  const ready = useDebouncedFitKey(key);
  const fit = useQuery({
    queryKey: ['decision-mock-fit', key],
    queryFn: () => ({ key, value: previewMockPaymentPlan(deal!, ev!, bps) }),
    enabled: editable && (onPlan || !!edited) && (step !== 'entry' || recommendation.isFetched) && ready,
    staleTime: Infinity,
    retry: false,
  });
  const result = currentFit(key, fit.data);
  const original = ev?.as_is.scenarios.find((scenario) => scenario.scenario === 'base');
  const mockSaved = savedFit.data ? mockPlan(savedFit.data, cap == null ? undefined : true) : undefined;
  const saved = mockSaved && original ? {
    ...mockSaved, lowest: original.lowest_balance_minor, margin: original.lowest_headroom_minor,
    gap: original.lowest_headroom_minor.replace(/^-/, ''), cash: original.hard_feasible,
    firstShortfall: original.first_breach_date, points: series.data?.points ?? mockSaved.points,
  } : undefined;
  if (dealQuery.isPending || !!deal?.live_evaluation_id && (evaluation.isPending || (valid && savedFit.isPending))) {
    return <Screen title="Order details" back><Loading /></Screen>;
  }
  if (!valid || !deal || !ev || !saved || !verdict || deal.status === 'committed' || deal.status === 'closed') {
    return step === 'entry' ? <Redirect href={{ pathname: '/deals/[id]/workflow', params: { id: routes.id } }} />
      : <WorkflowFallback onPress={() => routes.workflow()} />;
  }
  const info: Order = { customer: names[deal.inputs.customer_id ?? ''] ?? 'Customer', value: deal.order_value_minor, delivery: deal.inputs.delivery_date, currency: deal.currency };
  const baseline: PaymentDraft = { bps: full ? draftBps ?? 0 : 0, advanceDate: '', remainingDate: saved.remainingDate ?? '' };
  const checked = result && mockPlan(result, cap != null && bps <= cap);
  const without = ev.baseline.find((scenario) => scenario.scenario === 'base');
  const details = () => routes.push('details');
  const edit = editable ? () => routes.push('plan') : undefined;
  if (step === 'details') return <FinancialDetailsScreen order={info} saved={saved} plan={edited ? checked : saved} draft={edited}
    points={edited ? checked?.points : saved.points} savedPoints={saved.points}
    without={without ? { lowest: without.lowest_balance_minor, cash: without.hard_feasible } : undefined}
    impact={cashDifference((edited ? checked : saved)?.lowest, without?.lowest_balance_minor) ?? undefined}
    verdict={verdict} checkedAt={ev.evaluated_at} error={fit.isError} calculation={() => routes.workflow()}
    report={() => routes.report(ev.id)} />;
  if (step === 'review') {
    return <ReviewScreen order={info} plan={saved} verdict={verdict}
      checks={approvalChecks(reviewed === ev.id && saved.cash, saved.policy === true, canApprove(role))} change={edit}
      extraBlock={reviewed !== ev.id ? 'The assessment changed. Open the order again.' : undefined}
      confirmLabel={t('ctaProceed')} disclosure={t('sandboxNote')}
      confirm={() => router.replace({ pathname: '/deals/[id]/approve', params: { id: routes.id, optionKey: 'as_is' } })} />;
  }
  if (onPlan && editable) {
    return <PlanScreen order={info} verdict={verdict} saved={saved} full={full} baseline={baseline}
      draft={edited ?? baseline} checked={checked} checking={!checked && !fit.isError} error={fit.isError}
      recommended={full && draftBps != null} maxBps={cap === 10000 ? undefined : cap}
      update={(terms) => state.setDraft({ context: scope, terms })} details={details} other={routes.negotiate}
      retry={() => void fit.refetch()} review={result ? () => {
        preview.show(result, { kind: 'saved' });
        routes.workflow(false, true);
      } : undefined} demo />;
  }
  return <EntryScreen order={info} verdict={verdict} saved={saved} draft={edited} details={details}
    edit={edit} other={editable ? routes.negotiate : undefined} workflow={() => routes.workflow()}
    review={verdict === 'safe' ? () => routes.push('review', ev.id) : undefined} reviewLabel={t('ctaProceed')} />;
}

function WorkflowFallback({ onPress }: { onPress: () => void }) {
  return <Screen title="Order details" back>
    <Banner tone="soft">Open the order workflow to review its inputs, assessment or payment history.</Banner>
    <Button label="Open order workflow" onPress={onPress} />
  </Screen>;
}

function Identity({ order }: { order: Order }) {
  const { colors, lang } = usePrefs();
  return <View style={{ gap: 2 }}>
    <Heading title={order.customer} />
    <T fig style={{ fontSize: 20, fontFamily: fonts.figBold }}>{formatMoney(order.value, order.currency)}</T>
    <T style={{ color: colors.muted }}>Delivery · {formatDay(order.delivery, lang, true)}</T>
  </View>;
}

function EntryScreen({ order, saved, draft, verdict, review, reviewLabel, edit, details, ask, other, workflow, noSolution }: {
  order: Order; saved: Plan; draft?: PaymentDraft; verdict: DecisionVerdict; review?: () => void; reviewLabel: string;
  edit?: () => void; details: () => void; ask?: () => void; other?: () => void; workflow: () => void; noSolution?: boolean;
}) {
  const { lang } = usePrefs();
  const context = [order.customer, formatMoney(order.value, order.currency)].join(' · ');
  return (
    <Screen title="Order details" back bar={verdict === 'risk' ? <StickyBar><ConsultButton snapshot={context} /></StickyBar>
      : review ? <StickyBar><Button label={reviewLabel} onPress={review} /></StickyBar> : undefined}>
      <Heading title={order.customer} />
      <Assessment plan={saved} verdict={verdict} currency={order.currency} />
      {verdict === 'risk' && noSolution ? <Card><T>We couldn&apos;t find payment terms that make this order safe.</T></Card> : null}
      <Heading title="Order summary" />
      <Pair>
        <Metric label="Order value" value={formatMoney(order.value, order.currency)} />
        <Metric label="Delivery" value={formatDay(order.delivery, lang, true)} />
      </Pair>
      <Payments plan={saved} currency={order.currency} />
      {draft && edit ? <Card tone="soft"><T>You have unsaved payment changes ({draft.bps / 100}% upfront).</T>
        <Button variant="outline" label="Continue editing" onPress={edit} /></Card> : null}
      {verdict === 'risk' ? <NextStepGrid ask={ask} edit={edit} other={other} details={details} /> : (
        <List>
          {edit ? <Row icon="receipt" title="Edit payment terms" onPress={edit} /> : null}
          <Row icon="signal" title="See financial details" onPress={details} />
        </List>
      )}
      {verdict === 'risk' ? null : <Button variant="outline" label="Open order workflow" onPress={workflow} />}
    </Screen>
  );
}

function NextStepGrid({ ask, edit, other, details }: { ask?: () => void; edit?: () => void; other?: () => void; details: () => void }) {
  const { colors } = usePrefs();
  const tile = (title: string, body: string, action: () => void, wide = false) => (
    <Pressable accessibilityRole="button" accessibilityLabel={title + '. ' + body} onPress={action}
      style={({ pressed }) => ({ flex: 1, minWidth: 0, minHeight: wide ? 75 : 143, gap: 5, justifyContent: 'center', padding: 14,
        borderRadius: 16, borderColor: colors.line, borderWidth: 1, backgroundColor: pressed || wide ? colors.accentSoft : colors.surface })}>
      <T style={{ fontFamily: fonts.textBold, fontSize: 17 }}>{title}</T><T>{body}</T>
    </Pressable>
  );
  return <View style={{ gap: 10 }}>
    <Heading title="What you can do" />
    {ask ? tile('Ask OrderFit', 'See what happens if something changes.', ask, true) : null}
    {edit || other ? <Pair>
      {edit ? tile('Change payment terms', 'Try a different payment plan.', edit) : null}
      {other ? tile('Other options', 'Find another way forward.', other) : null}
    </Pair> : null}
    <Row icon="signal" title="See financial details" onPress={details} />
  </View>;
}

function PlanScreen({ order, saved, full, verdict, baseline, draft, checked, checking, error, maxBps, recommended,
  update, editDates, ask, details, other, retry, review, demo, missingRemaining }: {
  order: Order; saved: Plan; full: boolean; verdict: DecisionVerdict; baseline: PaymentDraft; draft?: PaymentDraft;
  checked?: Plan; checking: boolean; error: boolean; maxBps?: number | null; recommended: boolean; update: (value: PaymentDraft) => void;
  editDates?: boolean; ask?: () => void; details: () => void; other?: () => void; retry: () => void; review?: () => void; demo?: boolean;
  missingRemaining?: boolean;
}) {
  const [datesOpen, setDatesOpen] = useState(false);
  const amountOnly = draft?.exactAdvanceMinor != null && saved.bps == null && !recommended;
  return (
    <Screen title={full ? 'Order details' : 'Edit payment terms'} back
      bar={<StickyBar><Button label={demo ? 'See checked plan' : 'Save and reevaluate'} disabled={!review || checking} onPress={review ?? (() => {})} /></StickyBar>}>
      {full ? <><Identity order={order} /><Assessment plan={saved} verdict={verdict} currency={order.currency} /></> : null}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', gap: 6, alignItems: 'center' }}>
        <Heading title={full ? 'Make it work' : 'Payment terms'} />
        {ask ? <Button variant="outline" label="Ask OrderFit" onPress={() => { if (draft) update(draft); ask(); }} /> : null}
      </View>
      <T style={{ fontFamily: fonts.textSemi }}>{full ? 'Get some money upfront' : 'Choose how much your customer pays upfront'}</T>
      {amountOnly ? <T>Current terms specify an upfront amount. Choose a percentage to change it.</T> : null}
      {draft ? <PercentageControl bps={draft.bps} baseline={baseline.bps} recommended={recommended} maxBps={maxBps} amountOnly={amountOnly}
        onChange={(bps) => update({ ...draft, bps, exactAdvanceMinor: undefined })} onReset={() => update(baseline)} /> : null}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
        <Heading title="Payments" />
        {editDates && draft ? <Button variant="outline" label="Edit payment dates" onPress={() => setDatesOpen(true)} /> : null}
      </View>
      <Payments plan={checking ? undefined : checked} draft={draft} currency={order.currency} />
      {missingRemaining ? <Banner tone="warn">Choose a remaining payment date to check this plan.</Banner> : null}
      <PlanResultCard plan={checked} checking={checking} error={error} retry={retry} currency={order.currency} verdict={verdict} />
      {maxBps != null && checked ? <Card><T>
        {checked.policy === true ? 'Within your business policy.' : 'This plan does not meet your business policy.'} Your upfront limit is {maxBps / 100}%.
      </T></Card> : null}
      <List>
        <Row icon="signal" title="See financial details" onPress={() => { if (draft) update(draft); details(); }} />
        {other ? <Row icon="chevron" title="Explore other options" onPress={other} /> : null}
      </List>
      {datesOpen && draft ? <DateSheet draft={{ ...draft, advanceDate: draft.advanceDate || checked?.advanceDate || '' }} onCancel={() => setDatesOpen(false)}
        onSave={(value) => { update(value); setDatesOpen(false); }} /> : null}
    </Screen>
  );
}

function ReviewScreen({ order, plan, verdict, checks, confirm, confirmLabel, disclosure, change, extraBlock, error, busy }: {
  order: Order; plan: Plan; verdict: DecisionVerdict; checks: ReturnType<typeof approvalChecks>;
  confirm: () => void; confirmLabel: string; disclosure: string; change?: () => void; extraBlock?: string; error?: string; busy?: boolean;
}) {
  const router = useRouter();
  const allowed = checks.allowed && !extraBlock;
  return (
    <Screen title="Review" back bar={<StickyBar>
      {allowed ? <Button label={confirmLabel} busy={busy} onPress={confirm} /> : <>
        <T>You can&apos;t confirm this plan yet.</T>
        <Button label={change && (!checks.cash || !checks.policy) ? 'Change payment plan' : 'Back to plan'} variant="outline"
          onPress={change && (!checks.cash || !checks.policy) ? change : () => router.back()} />
      </>}
    </StickyBar>}>
      <Heading title="Review payment plan" />
      <Identity order={order} />
      {plan.bps != null ? <T fig style={{ fontSize: 40, fontFamily: fonts.figBold }}>{plan.bps / 100}% upfront</T> : null}
      <Payments plan={plan} currency={order.currency} />
      <Assessment plan={plan} verdict={verdict} currency={order.currency} result />
      <Card>
        <Check label="Cash safety" pass={checks.cash}>The reviewed terms must protect your reserve.</Check>
        <Check label="Business policy" pass={checks.policy}>The reviewed terms must meet your business policy.</Check>
        <Check label="Your permission" pass={checks.permission}>Ask your business owner to confirm this order.</Check>
      </Card>
      {error ? <Banner tone="bad">{error}</Banner> : null}
      {extraBlock ? <Banner tone="warn">{extraBlock}</Banner> : null}
      <T>{disclosure}</T>
    </Screen>
  );
}

function Check({ label, pass, children }: { label: string; pass: boolean; children: ReactNode }) {
  return <View style={{ paddingVertical: 8, gap: 4 }}>
    <T style={{ fontFamily: fonts.textBold }}>{label}</T>
    <T>{pass ? '✓ Passed' : children}</T>
  </View>;
}

function SuccessScreen() {
  const router = useRouter();
  const { receipt } = useDecisionState();
  const back = () => router.dismissTo('/orders');
  if (!receipt) return <WorkflowFallback onPress={back} />;
  return <Screen title="Order confirmed" back={back} bar={<StickyBar><Button label="Back to orders" onPress={back} /></StickyBar>}>
    <Heading title={receipt.customer} />
    <Card><SummaryRow label="Upfront payment" value={receipt.advance} /><SummaryRow label="Remaining payment" value={receipt.remaining} last /></Card>
  </Screen>;
}
