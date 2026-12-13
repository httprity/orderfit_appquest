import { useQuery } from '@tanstack/react-query';
import { Redirect, useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Text, View } from 'react-native';

import { useConsultAction } from '@/components/ConsultButton';
import { StandaloneOrderDraft } from '@/components/StandaloneOrderDraft';
import { validDate } from '@/components/OrderTermsFields';
import { fonts } from '@/constants/theme';
import { isFeatureAvailable } from '@/lib/api/availability';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import { previewOrderFit, type FitResponse } from '@/lib/api/fit';
import {
  canApprove, canWrite, fitInput, previewMockPaymentPlan, useAcceptOrder, useAdvancePolicy,
  useBusinessId, useDeal, useEvaluation, useMobileEvaluation, useMobileSeries, useOrder, useRecommendedTerms,
  useRole, useSeries, useStandaloneOrderReview, type FitResult,
} from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { useSession } from '@/lib/auth/session';
import type { MobileEvaluationView } from '@/lib/api/orderfit';
import type { SeriesPoint } from '@/lib/api/screen-types';
import { config } from '@/lib/config';
import { formatDay, formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { decisionError, engineText, useTx, type Tx } from '@/lib/decision-text';
import { approvalChecks, currentFit, decisionVerdict, fitKey, type DecisionVerdict, type PaymentDraft } from '@/lib/order-decision';
import { AskOrderFitScreen, MockAskOrderFitScreen } from './AskOrderFitScreen';
import { Assessment, DateSheet, Notices, Payments, PercentageControl, PlanResultCard, type Plan, type PlanNotice } from './DecisionControls';
import { FinancialDetailsScreen, type ForecastPoint } from './FinancialDetailsScreen';
import { useDecisionState } from './DecisionState';
import { SavePlanScreen, useSavePlan, type ProposedTerms } from './SavePlan';
import {
  AskBadge, BlockedNote, Bento, Body, CheckRow, DScreen, Figure, GhostButton, KeyValueRow, Meta, NextStepGrid,
  OrderIdentity, PageTitle, PlanResultCard as ResultCard, PolicyNote, PrimaryButton, RowLinks, Section, SecondaryButton,
  SectionTitle, Subhead, SuccessMark, Tile, type ResultState,
  useD,
} from './kit';

type Step = 'entry' | 'plan' | 'details' | 'review' | 'ask' | 'success';
type Order = { customer: string; reference?: string | null; value?: string | null; delivery?: string | null; currency?: string };

function useOrderDecisionRoutes() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  return {
    id,
    push: (step: Step, reviewed?: string, from?: 'plan') => router.push({ pathname: '/deals/[id]/decision', params: { id, step, reviewed, from } }),
    workflow: (adopt?: boolean, fitted?: boolean) => router.push({ pathname: '/deals/[id]/workflow', params: { id, adopt: adopt ? '1' : undefined, fitted: fitted ? '1' : undefined } }),
    negotiate: () => router.push({ pathname: '/deals/[id]/negotiate', params: { id } }),
    report: (evaluationId: string) => router.push({ pathname: '/plan/pay', params: { evaluationId } }),
    /** Live: the accepted evaluation id from the server's acceptance response, so the receipt survives a reload. */
    success: (evaluation?: string) => router.replace({ pathname: '/deals/[id]/decision', params: { id, step: 'success', evaluation } }),
  };
}

export function OrderDecision({ step }: { step: Step }) {
  return step === 'success' ? <SuccessScreen /> : config.dataMode === 'mock' ? <MockDecision step={step} /> : <LiveDecision step={step} />;
}

/** Report purchase exists only where the build offers it (demo billing); live builds hide the entry. */
const reportAvailable = isFeatureAvailable('reportPurchase', config.dataMode);

/** Why no percentage is recommended, from the engine's minimum-advance answer. Amounts are the server's. */
function liveMinimumNote(min: FitResponse | undefined, currency: string | undefined, tx: Tx): string {
  const m = min?.minimum_advance;
  if (min?.result_role === 'minimum_outside_policy' && m?.financial_minor) {
    return tx('The smallest upfront payment that keeps your cash safe ({amount}) is above your business limit.', { amount: formatMoney(m.financial_minor, currency) });
  }
  const bound = m?.within_policy_minor ?? m?.financial_minor;
  if (m?.minimum_is_lower_bound && bound) return tx("OrderFit needs at least {amount} upfront. The exact minimum couldn't be confirmed.", { amount: formatMoney(bound, currency) });
  if (m?.status === 'proven_infeasible') return tx("Upfront payment alone can't make this order safe within your business limit.");
  return tx("OrderFit couldn't confirm a recommended percentage, so your current terms are shown.");
}

function useDebouncedFitKey(key: string | null) {
  const [ready, setReady] = useState<string | null>(null);
  useEffect(() => {
    const timer = setTimeout(() => setReady(key), 350);
    return () => clearTimeout(timer);
  }, [key]);
  return ready === key;
}

function liveNotices(summary: MobileEvaluationView['summary'] | FitResponse['result'], extra: readonly { code: string; message: string }[] = [], tx?: Tx): PlanNotice[] {
  const notices: PlanNotice[] = [...extra, ...(summary?.messages ?? [])].map((notice) => ({ code: notice.code, text: tx ? engineText(notice, tx) : notice.message }));
  if (summary?.current_plan?.headline.pre_existing_shortfall) notices.push({ code: 'preExisting' });
  return notices;
}

function livePlan(summary: MobileEvaluationView['summary'] | FitResponse['result'], points?: readonly SeriesPoint[],
  extra?: readonly { code: string; message: string }[], tx?: Tx): Plan | undefined {
  const figures = summary?.current_plan;
  if (!figures || summary?.verdict !== 'final') return;
  return {
    lowestDate: figures.headline.lowest_cash_date, notices: liveNotices(summary, extra, tx),
    // The engine's cash check: "safe", or "existing_shortfall" (passes, but the business is already below its reserve
    // without the order). Only "unsafe" fails it. Policy is a separate check.
    cash: figures.financial_risk === 'safe' ? figures.headline.reserve_protected : figures.financial_risk === 'existing_shortfall',
    preExisting: figures.financial_risk === 'existing_shortfall', policy: figures.policy_compliant,
    lowest: figures.headline.lowest_cash_minor, gap: figures.headline.extra_cash_needed_minor, margin: figures.headline.above_reserve_minor,
    firstShortfall: figures.headline.first_shortfall_date, advance: figures.advance_minor, advanceDate: figures.advance_date,
    // Amount-based terms carry no percentage; a zero amount is plainly 0%, anything else stays unlabelled.
    remaining: figures.remaining_minor, remainingDate: figures.remaining_date, bps: figures.advance_bps ?? (figures.advance_minor === '0' ? 0 : null),
    reserve: points?.[0]?.reserve_minor, points,
  };
}

function mockNotices(fit: FitResult): PlanNotice[] {
  return [
    fit.baseline_first_breach_date ? { code: 'baselineBelow', date: fit.baseline_first_breach_date } as const : null,
    fit.beyond_coverage ? { code: 'beyondCoverage', date: fit.coverage_through } as const : null,
  ].filter((notice): notice is NonNullable<typeof notice> => !!notice);
}

function mockPlan(fit: FitResult, policy?: boolean): Plan {
  const remaining = fit.payments.find((line) => line.key === 'remaining');
  return {
    remainingBps: remaining?.bps ?? null, lowestDate: fit.lowest_date, notices: mockNotices(fit),
    cash: fit.hard_feasible, policy, lowest: fit.lowest_balance_minor, gap: fit.funding_gap_minor, margin: fit.lowest_headroom_minor,
    firstShortfall: fit.first_breach_date, advance: fit.payments.find((line) => line.key === 'advance')?.amountMinor ?? '0',
    advanceDate: fit.payments.find((line) => line.key === 'advance')?.date,
    remaining: fit.payments.find((line) => line.key === 'remaining')?.amountMinor ?? '0',
    remainingDate: fit.payments.find((line) => line.key === 'remaining')?.date,
    bps: fit.advanceBps, reserve: fit.reserve_minor, points: fit.series.points,
  };
}

function LiveDecision({ step }: { step: Step }) {
  const tx = useTx();
  const routes = useOrderDecisionRoutes();
  const { reviewed, from } = useLocalSearchParams<{ reviewed?: string; from?: string }>();
  const { t } = usePrefs();
  const role = useRole();
  const business = useBusinessId();
  const names = useCustomerNames();
  const decision = useDecisionState();
  const { state: session } = useSession();
  const review = useStandaloneOrderReview(routes.id);
  // The engine's display percentage for the exact amount being saved, kept only to label that same amount on Review.
  const savingLabel = useRef<{ advanceMinor: string; bps?: number | null; advanceDate: string; remainingDate: string } | null>(null);
  const save = useSavePlan({
    business, orderId: routes.id, userScope: session.status === 'signed-in' ? session.userId : '',
    onAssessed: (evaluationId) => {
      decision.setDraft(undefined);
      decision.setProposal(savingLabel.current ? { evaluationId, ...savingLabel.current } : undefined);
      routes.push('review', evaluationId, 'plan');
    },
  });
  const record = review.data;
  const order = record?.order;
  const evaluation = useMobileEvaluation(record?.confirmed_snapshot ? record.latest_evaluation_id : null);
  const ev = evaluation.data;
  const accept = useAcceptOrder(routes.id);
  const acceptKey = useRef<{ id: string; key: string } | null>(null);
  const headlineScenario = ev?.summary?.current_plan?.headline.scenario;
  const series = useMobileSeries(ev?.id, 'accept_as_is', headlineScenario ?? 'base');
  const saved = livePlan(ev?.summary, series.data?.points, undefined, tx);
  const verdict = ev?.summary?.verdict === 'final' ? decisionVerdict(ev.summary.status) : null;
  const scope = JSON.stringify([business, routes.id, ev?.id, ev?.snapshot_id, record?.input_version, record?.financial_revision, role]);
  const valid = !!record && !!order && !!ev && !record.is_stale && !ev.is_stale &&
    ev.id === order.live_evaluation_id && ev.snapshot_id === record.confirmed_snapshot?.snapshot_id &&
    ev.input_version === record.input_version && ev.financial_revision === record.financial_revision;
  const editable = valid && canWrite(role) && !!order?.payment_terms;
  const full = step === 'entry' && verdict === 'adjust';
  const onPlan = step === 'plan' || full;
  const home = order?.customer_id ? names[order.customer_id] : undefined;
  const info: Order = { customer: home ?? tx('Customer'), reference: order?.public_ref, value: order?.order_value_minor, delivery: order?.delivery_date, currency: order?.currency };
  const consult = useConsultAction([info.customer, formatMoney(info.value, info.currency)].join(' · '));
  const minimum = useQuery({
    queryKey: ['decision-minimum', scope],
    enabled: editable && (full || step === 'entry' && verdict === 'risk'),
    queryFn: () => previewOrderFit(business, record!, { mode: 'minimum_advance' }),
    staleTime: Infinity,
    retry: false,
  });
  // "Recommended" only for the engine's proven minimum within policy. The amount is the engine's exact
  // advance_minor and the label is its own within_policy_display_bps: nothing is rounded or re-derived here.
  // Outside-policy, lower-bound or unproven minimums are never relabelled as a recommendation.
  const min = full ? minimum.data : undefined;
  const minPlan = min?.result?.verdict === 'final' ? min.result.current_plan : undefined;
  const displayBps = min?.minimum_advance?.within_policy_display_bps;
  const certified = min?.result_role === 'minimum_within_policy' && min.minimum_advance?.proven_minimum === true &&
    !min.minimum_advance.minimum_is_lower_bound && !!minPlan && displayBps != null &&
    min.minimum_advance.within_policy_minor === minPlan.advance_minor;
  const recommended = certified ? minPlan : undefined;
  const minimumNote = full && minimum.isFetched && !certified ? liveMinimumNote(min, order?.currency, tx) : undefined;
  const baseline: PaymentDraft | undefined = saved ? recommended ? {
    bps: displayBps!, labelBps: displayBps!, exactAdvanceMinor: recommended.advance_minor,
    advanceDate: recommended.advance_date ?? saved.advanceDate ?? '', remainingDate: recommended.remaining_date ?? saved.remainingDate ?? '',
  } : {
    bps: saved.bps ?? 0,
    exactAdvanceMinor: saved.bps == null ? saved.advance : undefined,
    advanceDate: saved.advanceDate ?? '', remainingDate: saved.remainingDate ?? '',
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
  const proposed = livePlan(response?.result, undefined, response?.notices, tx);
  // A qualified or withheld engine verdict is not a technical failure: say so, with the engine's reasons.
  const withheld: ResultState | undefined = response?.result && response.result.verdict !== 'final' ? {
    kind: 'idle', title: tx("OrderFit can't give a result for this plan yet."),
    body: [...response.notices, ...response.result.messages].map((notice) => engineText(notice, tx)).join(' ') || tx('Some information is missing or needs checking.'),
  } : undefined;

  // The save flow owns the screen while it runs: the order passes through draft and confirmed states on the way.
  if (save.state.kind !== 'idle') {
    return <SavePlanScreen state={save.state} customer={info.customer} onAcknowledge={save.acknowledge} onRetry={save.retry}
      onBack={save.reset} onWorkflow={() => { save.reset(); routes.workflow(); }} />;
  }
  if (review.isPending || (record?.latest_evaluation_id && record.confirmed_snapshot && evaluation.isPending)) {
    return <LoadingScreen />;
  }
  if (step === 'entry' && (!valid || !verdict || !saved)) return <StandaloneOrderDraft id={routes.id} />;
  if (!valid || !ev || !record || !saved || !verdict) {
    return <WorkflowFallback onPress={() => routes.workflow()} message={tx('Review the order inputs and run a fresh assessment.')} />;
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

  if (step === 'ask' && editable) return <AskOrderFitScreen business={business} review={record} customer={info.customer} draft={edited} verdict={verdict} current={saved.bps} />;
  if (step === 'details') return <FinancialDetailsScreen order={info} saved={saved} plan={edited ? proposed : saved} draft={edited}
    points={edited ? fittedPoints : saved.points} savedPoints={saved.points}
    without={edited && !sameHorizon ? undefined : without} verdict={verdict} checkedAt={asOf} error={fit.isError}
    calculation={() => routes.workflow()} report={reportAvailable ? () => routes.report(ev.id) : undefined} consult={consult} />;
  if (step === 'review') {
    const blockedByServer = accept.error instanceof ApiError && [403, 404, 409, 422].includes(accept.error.status);
    const fresh = ev.id === reviewed && !blockedByServer;
    const checks = approvalChecks(fresh && saved.cash, fresh && saved.policy === true, canApprove(role));
    // A plan saved as an exact amount has no percentage in the assessment; label it with the engine's display
    // percentage only when this is the very amount that was saved from the plan screen.
    const label = decision.proposal?.evaluationId === ev.id && decision.proposal.advanceMinor === saved.advance ? decision.proposal.bps : undefined;
    return <ReviewScreen order={info} plan={saved.bps == null && label != null ? { ...saved, bps: label } : saved} verdict={verdict} checks={checks} checked={fresh} saved={from !== 'plan'}
      extraBlock={!fresh ? tx('The reviewed assessment is unavailable or has changed. Open the order again.') : !ev.summary?.current_plan?.eligible_to_accept ? tx('The saved assessment has additional acceptance requirements.') : undefined}
      error={accept.error ? decisionError(accept.error, tx) : undefined}
      busy={accept.isPending} editTerms={editable ? startEdit : undefined} confirmLabel={t('acceptOrder')} disclosure={t('acceptOrderExplain')}
      confirm={() => {
        if (!checks.allowed || !ev.summary?.current_plan?.eligible_to_accept || accept.isPending) return;
        if (acceptKey.current?.id !== ev.id) acceptKey.current = { id: ev.id, key: newIdempotencyKey() };
        accept.mutate({ evaluationId: ev.id, key: acceptKey.current.key }, { onSuccess: (receipt) => {
          decision.setDraft(undefined);
          decision.setProposal(undefined);
          routes.success(receipt.evaluation_id);
        } });
      }} />;
  }
  if (onPlan && editable && baseline) {
    const reviewPlan = proposed && proposed.cash && proposed.policy !== false ? response?.result?.current_plan : undefined;
    return <PlanScreen order={info} verdict={verdict} saved={saved} full={full} baseline={baseline} draft={draft}
      checked={proposed} checking={full && minimum.isPending || (key !== null && !response && !fit.isError)}
      error={fit.isError || (response !== undefined && !response.result)} override={withheld}
      recommended={!!recommended} recommendNote={minimumNote}
      maxBps={response?.policy.max_advance_bps ?? minimum.data?.policy.max_advance_bps}
      update={(terms) => decision.setDraft({ context: scope, terms })} editDates ask={asks} details={details} other={other}
      missingRemaining={!!draft && !draft.remainingDate && !fullyPrepaid}
      reviewLabel={tx('Save and review plan')}
      retry={() => void fit.refetch()} review={reviewPlan && draft ? () => {
        // Exactly the plan the engine just checked: the exact amount or the percentage, and the dates it used.
        const terms: ProposedTerms = draft.exactAdvanceMinor != null ? { advance_amount_minor: draft.exactAdvanceMinor } : { advance_bps: draft.bps };
        if (reviewPlan.advance_minor !== '0' && reviewPlan.advance_date) terms.advance_date = reviewPlan.advance_date;
        if (reviewPlan.remaining_date) terms.remaining_date = reviewPlan.remaining_date;
        savingLabel.current = { advanceMinor: reviewPlan.advance_minor, bps: draft.exactAdvanceMinor != null ? draft.labelBps : draft.bps,
          advanceDate: reviewPlan.advance_date ?? '', remainingDate: reviewPlan.remaining_date ?? '' };
        save.start({ checked: { evaluationId: ev.id, version: record.version, inputVersion: record.input_version, financialRevision: record.financial_revision }, terms });
      } : undefined} />;
  }
  return <EntryScreen order={info} verdict={verdict} saved={saved} draft={edited} details={details}
    edit={editable ? startEdit : undefined} ask={asks} other={other} consult={consult}
    noSolution={minimum.data?.minimum_advance?.status === 'proven_infeasible' ? {} : undefined}
    review={verdict === 'safe' ? () => routes.push('review', ev.id) : undefined} reviewLabel={t('acceptOrder')} />;
}

function MockDecision({ step }: { step: Step }) {
  const tx = useTx();
  const routes = useOrderDecisionRoutes();
  const { reviewed } = useLocalSearchParams<{ reviewed?: string }>();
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
  const state = useDecisionState();
  const verdict = decisionVerdict(ev?.decision);
  const valid = Boolean(deal && ev && !deal.is_stale && !ev.is_stale && deal.live_evaluation_id === ev.id);
  // Prototype §9: anyone who can view the order may explore plans (local, nothing saved);
  // only approvers get a confirm button on Review. Saved-order changes still need write access.
  const explore = valid;
  const editable = valid && canWrite(role);
  const scope = JSON.stringify([business, deal?.id, ev?.id, deal?.version, role, policy.data?.version]);
  const edited = state.draft?.context === scope ? state.draft.terms : undefined;
  const cap = policy.data ? fitInput.policyCapBps(policy.data.policy) : undefined;
  const draftBps = recommendation.data?.termsAlone ? recommendation.data.advanceBps : undefined;
  const full = step === 'entry' && verdict === 'adjust';
  const onPlan = step === 'plan' || full;
  const reviewingDraft = step === 'review' && reviewed === 'draft';
  const bps = edited?.bps ?? (full ? draftBps ?? 0 : 0);
  const customer = names[deal?.inputs.customer_id ?? ''] ?? tx('Customer');
  const consult = useConsultAction([customer, formatMoney(deal?.order_value_minor, deal?.currency)].join(' · '));
  const savedFit = useQuery({
    queryKey: ['decision-mock-saved', scope],
    enabled: valid,
    queryFn: () => previewMockPaymentPlan(deal!, ev!, 0),
    staleTime: Infinity,
    retry: false,
  });
  // Engine best case (everything paid upfront) decides whether any payment plan can make a risky order safe.
  const bestCase = useQuery({
    queryKey: ['decision-mock-best', scope],
    enabled: valid && verdict === 'risk' && step === 'entry',
    queryFn: () => previewMockPaymentPlan(deal!, ev!, 10000),
    staleTime: Infinity,
    retry: false,
  });
  const key = fitKey(scope, { bps, advanceDate: '', remainingDate: '' });
  const ready = useDebouncedFitKey(key);
  const fit = useQuery({
    queryKey: ['decision-mock-fit', key],
    queryFn: () => ({ key, value: previewMockPaymentPlan(deal!, ev!, bps) }),
    enabled: explore && (onPlan || !!edited || reviewingDraft) && (step !== 'entry' || recommendation.isFetched) && ready,
    staleTime: Infinity,
    retry: false,
  });
  const result = currentFit(key, fit.data);
  const original = ev?.as_is.scenarios.find((scenario) => scenario.scenario === 'base');
  const limited = cap != null && cap < 10000;
  const mockSaved = savedFit.data ? mockPlan(savedFit.data, limited ? true : undefined) : undefined;
  const saved = mockSaved && original ? {
    ...mockSaved, lowest: original.lowest_balance_minor, margin: original.lowest_headroom_minor,
    // The stored evaluation has no lowest date; keep the engine's only when it describes the same balance.
    lowestDate: mockSaved.lowest === original.lowest_balance_minor ? mockSaved.lowestDate : null,
    gap: original.lowest_headroom_minor.replace(/^-/, ''), cash: original.hard_feasible,
    firstShortfall: original.first_breach_date, points: series.data?.points ?? mockSaved.points,
  } : undefined;
  if (dealQuery.isPending || !!deal?.live_evaluation_id && (evaluation.isPending || (valid && savedFit.isPending))) {
    return <LoadingScreen />;
  }
  if (!valid || !deal || !ev || !saved || !verdict || deal.status === 'committed' || deal.status === 'closed') {
    return step === 'entry' ? <Redirect href={{ pathname: '/deals/[id]/workflow', params: { id: routes.id } }} />
      : <WorkflowFallback onPress={() => routes.workflow()} />;
  }
  const info: Order = { customer, value: deal.order_value_minor, delivery: deal.inputs.delivery_date, currency: deal.currency };
  const baseline: PaymentDraft = { bps: full ? draftBps ?? 0 : 0, advanceDate: '', remainingDate: '' };
  const checked = result && mockPlan(result, limited ? bps <= cap! : undefined);
  // The demo engine has no payment-date input, so edited dates are shown as needing a fresh check (never a stale result).
  const datesEdited = !!edited && !!checked && (!!edited.advanceDate && edited.advanceDate !== checked.advanceDate
    || !!edited.remainingDate && edited.remainingDate !== checked.remainingDate);
  const setTerms = (terms: PaymentDraft) => state.setDraft({ context: scope, terms: {
    ...terms,
    advanceDate: terms.advanceDate === checked?.advanceDate ? '' : terms.advanceDate,
    remainingDate: terms.remainingDate === checked?.remainingDate ? '' : terms.remainingDate,
  } });
  const without = ev.baseline.find((scenario) => scenario.scenario === 'base');
  const details = () => routes.push('details');
  const recommendNote = full && recommendation.isFetched && draftBps == null ? tx("Upfront payment alone can't make this order safe within your business limit.") : undefined;
  const edit = explore ? () => routes.push('plan') : undefined;
  const ask = explore ? () => routes.push('ask') : undefined;
  const other = editable ? routes.negotiate : undefined;
  if (step === 'ask' && explore) return <MockAskOrderFitScreen deal={deal} evaluation={ev} customer={customer} saved={saved}
    draft={edited} verdict={verdict} consult={consult} />;
  if (step === 'details') return <FinancialDetailsScreen order={info} saved={saved} plan={edited ? checked : saved} draft={edited}
    points={edited ? checked?.points : saved.points} savedPoints={saved.points}
    without={without ? { lowest: without.lowest_balance_minor, cash: without.hard_feasible } : undefined}
    verdict={verdict} checkedAt={ev.evaluated_at} error={fit.isError} calculation={() => routes.workflow()}
    report={reportAvailable ? () => routes.report(ev.id) : undefined} consult={consult} />;
  if (step === 'review') {
    // A draft is reviewed only when its check belongs to the exact inputs built on the plan screen.
    const plan = reviewingDraft ? (edited && !datesEdited ? checked : undefined) : reviewed === ev.id ? saved : undefined;
    const checks = approvalChecks(!!plan?.cash, plan?.policy !== false, canApprove(role));
    return <ReviewScreen order={info} plan={plan ?? saved} verdict={verdict} checks={checks} checked={!!plan} maxBps={limited ? cap : undefined}
      checking={reviewingDraft && !!edited && !checked && !fit.isError} saved={!reviewingDraft} editTerms={edit}
      extraBlock={!plan && !(reviewingDraft && !!edited) ? tx('The assessment changed. Open the order again.') : undefined}
      confirmLabel={tx('Confirm order')}
      confirm={() => {
        if (!plan || !checks.allowed) return;
        state.setDraft(undefined);
        state.setReceipt({ customer, advance: formatMoney(plan.advance, info.currency), remaining: formatMoney(plan.remaining, info.currency),
          pct: plan.bps, advanceDate: plan.advanceDate, remainingDate: plan.remainingDate, demo: true });
        routes.success();
      }} />;
  }
  if (onPlan && explore) {
    return <PlanScreen order={info} verdict={verdict} saved={saved} full={full} baseline={baseline}
      draft={edited ?? baseline} checked={checked} checking={!checked && !fit.isError} error={fit.isError}
      recommended={full && draftBps != null} recommendNote={recommendNote} maxBps={limited ? cap : undefined}
      update={setTerms} editDates details={details} other={other} ask={ask}
      retry={() => void fit.refetch()} reviewLabel={tx('Review payment plan')}
      override={datesEdited ? { kind: 'idle', title: tx('New dates need a fresh check.'),
        body: tx("Demo data: date changes aren't modelled here. With your real data, saving new dates rechecks your plan."),
        action: { label: tx('Use original dates'), onPress: () => setTerms({ ...(edited ?? baseline), advanceDate: '', remainingDate: '' }) } } : undefined}
      review={result && !datesEdited ? () => { state.setDraft({ context: scope, terms: edited ?? baseline }); routes.push('review', 'draft'); } : undefined} />;
  }
  const best = bestCase.data;
  return <EntryScreen order={info} verdict={verdict} saved={saved} draft={edited} details={details} consult={consult}
    edit={edit} ask={ask} other={other}
    noSolution={verdict === 'risk' && best && !best.hard_feasible ? { bestGap: best.funding_gap_minor } : undefined}
    review={verdict === 'safe' ? () => routes.push('review', ev.id) : undefined} reviewLabel={tx('Confirm order')} />;
}

function LoadingScreen() {
  const D = useD();
  const tx = useTx();
  return <DScreen title={tx('Order details')}><View style={{ gap: 12, marginTop: 12 }}>
    <View style={{ width: '60%', height: 28, borderRadius: 8, backgroundColor: D.skeleton }} />
    <View style={{ height: 150, borderRadius: 20, backgroundColor: D.skeleton }} />
    <View style={{ height: 92, borderRadius: 16, backgroundColor: D.skeleton }} />
  </View></DScreen>;
}

function WorkflowFallback({ onPress, message }: { onPress: () => void; message?: string }) {
  const tx = useTx();
  return <DScreen title={tx('Order details')} footer={<PrimaryButton label={tx('Open order workflow')} onPress={onPress} />}>
    <Body style={{ marginTop: 12 }}>{message ?? tx('Open the order workflow to review its inputs, assessment or payment history.')}</Body>
  </DScreen>;
}

function useDates() {
  const { lang } = usePrefs();
  return {
    short: (iso?: string | null) => formatDay(iso, lang),
    long: (iso?: string | null) => formatDay(iso, lang, true),
  };
}

function pctLabel(bps?: number | null) {
  return bps == null ? null : bps / 100 + '%';
}

/** A, C: the saved order's verdict. B: hands over to the plan screen. */
function EntryScreen({ order, saved, draft, verdict, review, reviewLabel, edit, details, ask, other, consult, noSolution }: {
  order: Order; saved: Plan; draft?: PaymentDraft; verdict: DecisionVerdict; review?: () => void; reviewLabel: string;
  edit?: () => void; details: () => void; ask?: () => void; other?: () => void; consult?: () => void;
  noSolution?: { bestGap?: string };
}) {
  const D = useD();
  const tx = useTx();
  const date = useDates();
  const money = (value?: string | null) => formatMoney(value, order.currency);
  const risky = verdict === 'risk';
  const footer = risky ? (consult ? <SecondaryButton label={tx('Talk to a consultant')} onPress={consult} /> : undefined)
    : review ? <PrimaryButton label={reviewLabel} onPress={review} /> : undefined;
  const upfrontMeta = saved.bps === 0 ? tx('No upfront payment') : [pctLabel(saved.bps), saved.advanceDate ? tx('by {date}', { date: date.short(saved.advanceDate) }) : null].filter(Boolean).join(' · ');
  const remainingMeta = [pctLabel(saved.remainingBps), saved.remainingDate ? tx('by {date}', { date: date.short(saved.remainingDate) }) : null].filter(Boolean).join(' · ');
  return (
    <DScreen title={tx('Order details')} subtitle={[order.customer, order.reference].filter(Boolean).join(' · ')} footer={footer}>
      <Assessment plan={saved} verdict={verdict} currency={order.currency} />
      <Notices items={saved.notices} top={12} />
      {risky && noSolution ? (
        <View style={{ marginTop: 16, paddingHorizontal: 2, gap: 4 }}>
          <Subhead header>{tx("We couldn't find a payment plan that makes this order safe.")}</Subhead>
          {noSolution.bestGap ? <Body style={{ color: D.text2 }}>{tx('Even if your customer paid everything upfront, your cash would still be {amount} below your reserve.', { amount: money(noSolution.bestGap) })}</Body> : null}
        </View>
      ) : null}
      <Section>
        <SectionTitle header>{tx('Order summary')}</SectionTitle>
        <Bento>
          <Tile label={tx('Order value')} value={money(order.value)} />
          <Tile label={tx('Delivery')} value={order.delivery ? date.long(order.delivery) : '—'} />
          <Tile label={tx('Upfront payment')} value={money(saved.advance)} meta={upfrontMeta || undefined} />
          <Tile label={tx('Remaining payment')} value={money(saved.remaining)} meta={remainingMeta || undefined} />
        </Bento>
      </Section>
      {draft && edit && !risky ? (
        <Text style={{ marginTop: 10, color: D.text2, fontFamily: fonts.text, fontSize: 15, lineHeight: 22 }}>
          {tx('You have unsaved payment changes ({pct} upfront).', { pct: draft.exactAdvanceMinor == null ? draft.bps / 100 + '%'
            : draft.labelBps != null ? draft.labelBps / 100 + '%' : money(draft.exactAdvanceMinor) })}{' '}
          <Text accessibilityRole="link" onPress={edit} style={{ color: D.brandInk, fontFamily: fonts.textSemi, textDecorationLine: 'underline' }}>{tx('Continue editing')}</Text>
        </Text>
      ) : null}
      {risky ? (
        <Section>
          <SectionTitle header>{tx('What you can do')}</SectionTitle>
          <NextStepGrid
            lead={ask ? { title: tx('Ask OrderFit'), body: tx('See what happens if something changes.'), icon: 'spark', tone: 'ask', onPress: ask } : undefined}
            pair={[
              edit ? { title: tx('Change payment terms'), body: tx('Try a different payment plan.'), icon: 'sliders', onPress: edit } : null,
              other ? { title: tx('Other options'), body: tx('Find another way forward.'), icon: 'branch', onPress: other } : null,
            ]}
            link={{ label: tx('See financial details'), icon: 'chart', onPress: details }} />
        </Section>
      ) : (
        <RowLinks top={20} items={[
          edit ? { label: tx('Edit payment terms'), onPress: edit } : null,
          { label: tx('See financial details'), onPress: details },
        ]} />
      )}
    </DScreen>
  );
}

/** B (full) and B′ (edit): one continuous screen, one primary action. */
function PlanScreen({ order, saved, full, verdict, baseline, draft, checked, checking, error, maxBps, recommended,
  update, editDates, ask, details, other, retry, review, reviewLabel, missingRemaining, override, recommendNote }: {
  order: Order; saved: Plan; full: boolean; verdict: DecisionVerdict; baseline: PaymentDraft; draft?: PaymentDraft;
  checked?: Plan; checking: boolean; error: boolean; maxBps?: number | null; recommended: boolean; update: (value: PaymentDraft) => void;
  editDates?: boolean; ask?: () => void; details: () => void; other?: () => void; retry: () => void; review?: () => void; reviewLabel: string;
  missingRemaining?: boolean; override?: ResultState;
  /** Why the engine has no recommended percentage (outside policy, lower bound, unproven). */
  recommendNote?: string;
}) {
  const D = useD();
  const tx = useTx();
  const date = useDates();
  const [datesOpen, setDatesOpen] = useState(false);
  // Saved amount terms with no engine percentage: the control shows no number until a percentage is chosen.
  const amountOnly = draft?.exactAdvanceMinor != null && draft.labelBps == null && draft.exactAdvanceMinor !== '0';
  const keep = (go: () => void) => () => { if (draft) update(draft); go(); };
  const limit = maxBps != null ? maxBps / 100 : null;
  const shownBps = !draft ? null : draft.exactAdvanceMinor == null ? draft.bps : draft.labelBps ?? (draft.exactAdvanceMinor === '0' ? 0 : null);
  const pct = shownBps == null ? null : shownBps / 100;
  return (
    <DScreen title={tx(full ? 'Order details' : 'Edit payment terms')}
      footer={<PrimaryButton label={reviewLabel} disabled={!review || checking} onPress={review ?? (() => {})} />}>
      <OrderIdentity customer={order.customer} reference={order.reference} value={formatMoney(order.value, order.currency)} delivery={order.delivery ? date.long(order.delivery) : undefined} />
      {full ? <View style={{ marginTop: 20 }}><Assessment plan={saved} verdict={verdict} currency={order.currency} /></View> : null}
      <Section gap={0}>
        <View style={{ minHeight: 44, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          <SectionTitle header>{tx(full ? 'Make it work' : 'Payment terms')}</SectionTitle>
          {ask ? <AskBadge onPress={keep(ask)} /> : null}
        </View>
        <Text style={{ marginTop: 2, color: D.text, fontFamily: fonts.textSemi, fontSize: 17, lineHeight: 24 }}>{tx(full ? 'Get some money upfront' : 'Choose how much your customer pays upfront')}</Text>
        {amountOnly ? <Meta style={{ marginTop: 4 }}>{tx('Current terms specify an upfront amount. Choose a percentage to change it.')}</Meta> : null}
        {draft ? <PercentageControl bps={draft.bps} baseline={baseline.bps} recommended={recommended} maxBps={maxBps} amountOnly={amountOnly}
          onChange={(bps) => update({ ...draft, bps, exactAdvanceMinor: undefined })} onReset={() => update(baseline)} /> : null}
        {recommendNote ? <PolicyNote>{recommendNote}</PolicyNote> : null}
      </Section>
      <Section top={12} gap={0}>
        <Payments plan={checking ? undefined : checked} draft={draft} currency={order.currency}
          editDates={editDates && draft ? () => setDatesOpen(true) : undefined} />
      </Section>
      {missingRemaining ? <PolicyNote>{tx('Choose a remaining payment date to check this plan.')}</PolicyNote> : null}
      <Section top={20} gap={0}>
        <PlanResultCard plan={checked} checking={checking} error={error} retry={retry} currency={order.currency} verdict={verdict} override={override} />
        {!checking && !override ? <Notices items={checked?.notices} /> : null}
        {limit != null && pct != null && !checking && checked ? (
          // The engine's policy check decides; the percentage only fills in the sentence.
          checked.policy === false || (checked.policy == null && pct > limit)
            ? <PolicyNote><Text style={{ fontFamily: fonts.textBold }}>{tx('Above your business limit.')}</Text> {tx("Your business allows up to {limit} upfront. This plan asks for {pct}, so it can't be confirmed.", { limit: limit + '%', pct: pct + '%' })}</PolicyNote>
            : <PolicyNote>{tx('Within your business limit. Your business allows up to {limit} upfront.', { limit: limit + '%' })}</PolicyNote>
        ) : null}
      </Section>
      <RowLinks top={24} items={[
        { label: tx('See financial details'), onPress: keep(details) },
        other ? { label: tx('Explore other options'), sub: tx('Such as financing, where available'), onPress: other } : null,
      ]} />
      {datesOpen && draft ? <DateSheet draft={{ ...draft, advanceDate: draft.advanceDate || checked?.advanceDate || '',
        remainingDate: draft.remainingDate || checked?.remainingDate || '' }}
        amounts={checked ? { upfront: formatMoney(checked.advance, order.currency), remaining: formatMoney(checked.remaining, order.currency), remainingBps: checked.remainingBps } : undefined}
        onCancel={() => setDatesOpen(false)}
        onSave={(value) => { update(value); setDatesOpen(false); }} /> : null}
    </DScreen>
  );
}

/** G: the plan, its result and three independent checks. Confirm renders only when all pass. */
function ReviewScreen({ order, plan, checks, checked, checking, maxBps, confirm, confirmLabel, disclosure, saved, editTerms, extraBlock, error, busy }: {
  order: Order; plan: Plan; verdict: DecisionVerdict; checks: ReturnType<typeof approvalChecks>; checked: boolean; checking?: boolean; maxBps?: number | null;
  confirm: () => void; confirmLabel: string; disclosure?: string;
  /** Saved terms (opened from A) rather than the draft from B. */
  saved: boolean; editTerms?: () => void; extraBlock?: string; error?: string; busy?: boolean;
}) {
  const D = useD();
  const tx = useTx();
  const router = useRouter();
  const date = useDates();
  const money = (value?: string | null) => formatMoney(value, order.currency);
  const allowed = checks.allowed && !extraBlock && checked;
  const limit = maxBps != null ? maxBps / 100 : null;
  const cashText = !checked ? tx('Not checked yet') : checks.cash && plan.preExisting ? tx('Passes the cash check · your cash is already below your reserve without this order')
    : checks.cash ? tx('Enough cash · {amount} above your reserve', { amount: money(plan.margin) })
    : tx('Short of cash · {amount} below your reserve', { amount: money(plan.gap) });
  const pctLimit = { limit: limit + '%' };
  const policyText = !checks.policy ? (limit != null ? tx('Above your {limit} upfront limit', pctLimit) : tx('Outside your business policy'))
    : limit != null ? tx('Within your {limit} upfront limit', pctLimit)
      : plan.policy === undefined ? tx('No upfront limit set') : tx('Within your business policy');
  const reasons = [
    checked && !checks.cash ? tx('This plan leaves you short of cash.') : null,
    !checked ? tx('This plan needs to be checked first.') : null,
    !checks.policy ? (limit != null ? tx('Your business allows up to {limit} upfront.', pctLimit) : tx('This plan is outside your business policy.')) : null,
    !checks.permission ? tx('Ask your business owner to confirm this order.') : null,
    extraBlock ?? null,
  ].filter((reason): reason is string => !!reason);
  const fixable = !checked || !checks.cash || !checks.policy;
  const back = () => router.back();
  const change = saved ? editTerms : back;
  return (
    <DScreen title={tx('Review')} subtitle={order.customer} footer={allowed ? <>
      <PrimaryButton label={confirmLabel} busy={busy} onPress={confirm} />
      <GhostButton label={tx(saved ? 'Back' : 'Edit plan')} onPress={back} />
    </> : <>
      {checking ? null : <BlockedNote reasons={reasons} lock={!fixable && !checks.permission} />}
      {fixable && change ? <PrimaryButton label={tx('Change payment plan')} onPress={change} />
        : <SecondaryButton label={tx(saved ? 'Back' : 'Back to plan')} onPress={back} />}
    </>}>
      <PageTitle header style={{ marginTop: 4 }}>{tx('Review payment plan')}</PageTitle>
      <Meta style={{ marginTop: 4, color: D.text2, fontSize: 16, lineHeight: 22 }}>{tx('{customer} · {amount} order', { customer: order.customer, amount: money(order.value) })}</Meta>
      {plan.bps != null ? (
        <View style={{ marginTop: 16, flexDirection: 'row', alignItems: 'baseline', gap: 6 }}>
          <Figure style={{ fontSize: 48, lineHeight: 50, letterSpacing: -0.96, fontFamily: fonts.figXBold }}>{plan.bps / 100}%</Figure>
          <Text style={{ color: D.text2, fontFamily: fonts.textSemi, fontSize: 20 }}>{tx('upfront')}</Text>
        </View>
      ) : null}
      <View style={{ marginTop: 16 }}>
        <KeyValueRow label={tx('Upfront payment')} sub={plan.bps === 0 ? tx('None') : plan.advanceDate ? tx('by {date}', { date: date.long(plan.advanceDate) }) : undefined} value={money(plan.advance)} />
        <KeyValueRow label={tx('Remaining payment')} sub={plan.remainingDate ? tx('by {date}', { date: date.long(plan.remainingDate) }) : undefined} value={money(plan.remaining)} last />
      </View>
      <View style={{ marginTop: 16 }}>
        {checking ? <ResultCard compact state={{ kind: 'checking' }} /> : checked ? <ResultCard compact state={plan.cash && plan.preExisting
          ? { kind: 'idle', title: tx('This order passes the cash check.'), body: tx('Your cash is already below your reserve without this order.') }
          : plan.cash ? { kind: 'safe', figure: money(plan.margin) }
          : { kind: 'notSafe', figure: money(plan.gap), tone: 'adjust' }} /> : null}
      </View>
      <View style={{ marginTop: 12 }} accessibilityLabel={tx('Checks before confirming')}>
        <CheckRow name={tx('Cash safety')} text={cashText} state={!checked ? 'wait' : checks.cash ? 'ok' : 'no'} />
        <CheckRow name={tx('Business policy')} text={policyText} state={checks.policy ? 'ok' : 'no'} />
        <CheckRow name={tx('Your permission')} text={tx(checks.permission ? 'You can confirm orders' : "You can view this plan, but you can't confirm orders")} state={checks.permission ? 'ok' : 'no'} />
      </View>
      {error ? <View accessibilityRole="alert" style={{ marginTop: 12, padding: 14, borderRadius: 14, borderWidth: 1, borderColor: D.risk.border, backgroundColor: D.risk.bg }}>
        <Text style={{ color: D.risk.ink, fontFamily: fonts.textSemi, fontSize: 15, lineHeight: 22 }}>{error}</Text>
      </View> : null}
      {disclosure ? <Meta style={{ marginTop: 16 }}>{disclosure}</Meta> : null}
    </DScreen>
  );
}

/** G✓: shown only after the confirmation succeeded; Back cannot return to Review. */
function SuccessScreen() {
  return config.dataMode === 'mock' ? <MockSuccess /> : <LiveSuccess />;
}

type ReceiptView = {
  customer: string; pct?: number | null; advance: string; remaining: string;
  advanceDate?: string | null; remainingDate?: string | null; demo?: boolean;
};

function ReceiptScreen({ receipt }: { receipt: ReceiptView }) {
  const D = useD();
  const tx = useTx();
  const router = useRouter();
  const date = useDates();
  const back = () => router.dismissTo('/orders');
  return (
    <DScreen footer={<PrimaryButton label={tx('Back to orders')} onPress={back} />}>
      <View style={{ alignItems: 'center', paddingTop: 48 }}>
        <SuccessMark />
        <Text accessibilityRole="header" style={{ marginTop: 20, color: D.text, fontFamily: fonts.textBold, fontSize: 26, lineHeight: 32 }}>{tx('Order confirmed')}</Text>
        <Body style={{ marginTop: 6, color: D.text2, textAlign: 'center' }}>{[receipt.customer, receipt.pct != null ? tx('{pct} upfront', { pct: receipt.pct / 100 + '%' }) : null].filter(Boolean).join(' · ')}</Body>
      </View>
      <View style={{ marginTop: 28 }}>
        <KeyValueRow label={tx('Upfront payment')} sub={receipt.pct === 0 ? tx('None') : receipt.advanceDate ? tx('by {date}', { date: date.long(receipt.advanceDate) }) : undefined} value={receipt.advance} />
        <KeyValueRow label={tx('Remaining payment')} sub={receipt.remainingDate ? tx('by {date}', { date: date.long(receipt.remainingDate) }) : undefined} value={receipt.remaining} last />
      </View>
      {receipt.demo ? <Meta style={{ marginTop: 20, textAlign: 'center' }}>{tx('Demo data: nothing was saved or sent.')}</Meta> : null}
    </DScreen>
  );
}

/** Demo: there is no server receipt, so the in-memory demo receipt is shown and clearly labelled. */
function MockSuccess() {
  const router = useRouter();
  const { receipt } = useDecisionState();
  if (!receipt) return <WorkflowFallback onPress={() => router.dismissTo('/orders')} />;
  return <ReceiptScreen receipt={receipt} />;
}

/**
 * Live: rebuilt from the server after every load. The order must be accepted, and the figures come from the
 * evaluation the acceptance response named, so a reload never shows figures the app kept in memory.
 */
function LiveSuccess() {
  const tx = useTx();
  const router = useRouter();
  const { id, evaluation } = useLocalSearchParams<{ id: string; evaluation?: string }>();
  const names = useCustomerNames();
  const order = useOrder(id);
  const accepted = useMobileEvaluation(order.data?.status === 'accepted' ? evaluation : undefined);
  if (order.isPending || (order.data?.status === 'accepted' && !!evaluation && accepted.isPending)) return <LoadingScreen />;
  const plan = accepted.data?.order_id === id ? livePlan(accepted.data.summary) : undefined;
  if (!order.data || order.data.status !== 'accepted' || !plan) {
    return <WorkflowFallback onPress={() => router.dismissTo('/orders')} message={tx('Open the order to see its confirmed terms.')} />;
  }
  const money = (value?: string | null) => formatMoney(value, order.data.currency);
  return <ReceiptScreen receipt={{
    customer: names[order.data.customer_id] ?? tx('Customer'), pct: plan.bps, advance: money(plan.advance), remaining: money(plan.remaining),
    advanceDate: plan.advanceDate, remainingDate: plan.remainingDate,
  }} />;
}
