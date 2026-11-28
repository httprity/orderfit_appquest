import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { View } from 'react-native';

import { OrderRef } from '@/components/CashResult';
import { SuccessCheck } from '@/components/SuccessCheck';
import {
  Banner,
  Button,
  Card,
  CheckboxCard,
  Empty,
  Field,
  Heading,
  Pill,
  QueryBoundary,
  Screen,
  SmsBubble,
  StickyBar,
  SummaryRow,
  T,
} from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import {
  canApprove,
  canPrepareTerms,
  useApproveAndSend,
  useApproveMobileBundle,
  useDeal,
  useEvaluation,
  useExecuteMobileBundle,
  useMessages,
  useMobileBundle,
  useMobileExecutionRun,
  useMobileOrderBundles,
  useRole,
  useStandaloneOrderReview,
} from '@/lib/api/hooks';
import {
  deriveSandboxLifecycleState,
  isAmbiguousExecutionError,
  isBundleUnavailableForApproval,
  selectOrderBundle,
} from '@/lib/api/sandbox-execution';
import { config } from '@/lib/config';
import { formatMoney, formatPercent } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Approve() {
  if (config.dataMode !== 'mock') return <LiveApprovalRoute />;
  return <MockApprove />;
}

function LiveApprovalRoute() {
  const { id, bundleId } = useLocalSearchParams<{ id: string; bundleId?: string }>();
  return <LiveApprove key={JSON.stringify([id, bundleId])} id={id} bundleId={bundleId} />;
}

function LiveApprove({ id, bundleId }: { id: string; bundleId?: string }) {
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const review = useStandaloneOrderReview(id);
  const orderBundles = useMobileOrderBundles(id);
  const bundle = useMobileBundle(bundleId);
  const matchingBundle = bundleId
    ? (bundle.data?.order_id === id ? bundle.data : selectOrderBundle(orderBundles.data, bundleId, id))
    : selectOrderBundle(orderBundles.data, undefined, id);
  const approve = useApproveMobileBundle(id, matchingBundle);
  const approval = approve.data ?? matchingBundle?.approval ?? null;
  const execute = useExecuteMobileBundle(id, matchingBundle, approval);
  const executionFromBundle = matchingBundle?.execution ?? null;
  const executionRun = useMobileExecutionRun(execute.data?.id ?? executionFromBundle?.id);
  const recordedRun = executionRun.data ?? execute.data ?? executionFromBundle ?? null;
  const [checked, setChecked] = useState(false);
  const [password, setPassword] = useState('');
  const [nowMs, setNowMs] = useState(() => Date.now());
  const expiresAt = matchingBundle?.expires_at;

  useEffect(() => {
    if (!expiresAt) return;
    const msLeft = new Date(expiresAt).getTime() - Date.now();
    const delay = msLeft <= 0 ? 0 : Math.min(msLeft + 50, 2_147_483_647);
    const timer = setTimeout(() => setNowMs(Date.now()), delay);
    return () => clearTimeout(timer);
  }, [expiresAt]);

  const latestBundleId = orderBundles.data?.[0]?.id ?? null;
  const stale = !!review.data?.is_stale || isBundleUnavailableForApproval(matchingBundle, latestBundleId, nowMs);
  const allowed = canApprove(role);
  const bundleLoaded = bundleId ? bundle.isSuccess || !!matchingBundle : orderBundles.isSuccess;
  const ready = checked && password.length > 0 && !!matchingBundle && review.isSuccess && bundleLoaded && !stale && allowed && !approval;
  const isAmbiguous = execute.isError && isAmbiguousExecutionError(execute.error);
  const lifecycle = deriveSandboxLifecycleState({
    approval,
    execution: recordedRun,
    isDispatching: execute.isPending,
    isAmbiguous,
  });

  if (!bundleId && orderBundles.isLoading) {
    return (
      <Screen title={t('approveBundle')} back>
        <QueryBoundary q={orderBundles}>{() => null}</QueryBoundary>
      </Screen>
    );
  }

  if ((bundleId && bundle.data && bundle.data.order_id !== id) || (!matchingBundle && (bundleId ? !bundle.isLoading : orderBundles.isSuccess))) {
    return (
      <Screen title={t('approveBundle')} back>
        <Banner tone="bad">{bundleId ? t('bundleOrderMismatch') : t('noPreparedMessage')}</Banner>
      </Screen>
    );
  }

  if (lifecycle === 'recorded' && recordedRun && matchingBundle) {
    return (
      <Screen
        title={t('approveBundle')}
        bar={
          <StickyBar>
            <Button label={t('done')} onPress={() => router.replace({ pathname: '/deals/[id]', params: { id } })} />
          </StickyBar>
        }
      >
        <View style={{ alignItems: 'center', gap: 12, paddingVertical: 24 }}>
          <SuccessCheck />
          <Heading title={t('sandboxRecorded')} centered />
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Pill tone="neutral">{t('sandboxBadge')}</Pill>
            <Pill tone="neutral">{recordedRun.channel.toUpperCase()}</Pill>
            <Pill tone="good">{recordedRun.status.toUpperCase()}</Pill>
          </View>
        </View>
        <Banner tone="soft">{t('sandboxReceiptNote')}</Banner>
        <Card style={{ gap: 8 }}>
          <SummaryRow label="Run ID" value={recordedRun.id} />
          <SummaryRow label={t('recipientEmail')} value={recordedRun.recipient} />
          <SummaryRow label="Subject" value={recordedRun.subject} />
          <SummaryRow label="Transport" value={recordedRun.receipt.simulated_transport} />
          <SummaryRow label="Status" value={recordedRun.status.toUpperCase()} />
          <SummaryRow label="Recorded" value={recordedRun.receipt.recorded_at} last />
          <T style={{ color: colors.ink, fontSize: 14, lineHeight: 20 }}>{recordedRun.body}</T>
        </Card>
      </Screen>
    );
  }

  if (approval && matchingBundle) {
    const executeConflict = execute.error instanceof ApiError && execute.error.status === 409;
    const executeForbidden = execute.error instanceof ApiError && execute.error.status === 403;
    const pending = lifecycle === 'pending';
    return (
      <Screen
        title={t('approveBundle')}
        back
        bar={
          <StickyBar>
            {isAmbiguous ? (
              <View style={{ gap: 8 }}>
                <Button
                  label={t('retryDispatch')}
                  busy={execute.isPending}
                  onPress={() => execute.mutate()}
                />
                <Button
                  label={t('checkSavedReceipt')}
                  variant="outline"
                  busy={bundle.isFetching || executionRun.isFetching}
                  onPress={() => {
                    void bundle.refetch();
                    void executionRun.refetch();
                  }}
                />
              </View>
            ) : (
              <Button
                label={t('dispatchSandbox')}
                busy={execute.isPending}
                disabled={!allowed || stale || execute.isPending}
                onPress={() => execute.mutate()}
              />
            )}
          </StickyBar>
        }
      >
        <View style={{ alignItems: 'center', gap: 12, paddingVertical: 24 }}>
          {pending ? null : <SuccessCheck />}
          <Heading title={pending ? t('dispatchPending') : t('bundleApproved')} centered />
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Pill tone="neutral">{t('sandboxBadge')}</Pill>
            <Pill tone="neutral">{matchingBundle.channel.toUpperCase()}</Pill>
            <Pill tone={pending ? 'warn' : 'good'}>{pending ? 'PENDING' : 'APPROVED'}</Pill>
          </View>
        </View>
        {isAmbiguous ? <Banner tone="warn">{t('dispatchAmbiguousNote')}</Banner> : null}
        {stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
        {!allowed ? <Banner tone="warn">{t('noPermission')}</Banner> : null}
        {execute.isError && !isAmbiguous ? (
          <Banner tone="bad">
            {executeConflict ? t('conflict') : executeForbidden ? t('noPermission') : t('errorGeneric')}
          </Banner>
        ) : null}
        <Card style={{ gap: 8 }}>
          <SummaryRow label={t('recipientEmail')} value={matchingBundle.recipient} />
          <SummaryRow label="Subject" value={matchingBundle.subject} />
          <SummaryRow label="Approval" value={approval.decision.toUpperCase()} last />
          <T style={{ color: colors.ink, fontSize: 14, lineHeight: 20 }}>{matchingBundle.body}</T>
        </Card>
      </Screen>
    );
  }

  const bar = (
    <StickyBar>
      <Button
        label={t('approveBundle')}
        busy={approve.isPending}
        disabled={!ready}
        onPress={() => {
          approve.mutate(password);
          setPassword('');
        }}
      />
    </StickyBar>
  );

  const authError =
    approve.error instanceof ApiError &&
    (approve.error.status === 401 || approve.error.code === 'INVALID_CREDENTIALS' || approve.error.code === 'STEP_UP_INVALID');
  const conflict = approve.error instanceof ApiError && approve.error.status === 409;

  return (
    <Screen
      title={t('approveBundle')}
      back
      bar={bar}
      right={review.data ? <OrderRef value={review.data.order.public_ref} /> : undefined}
    >
      <Heading title={t('reviewBundle')} centered />
      <QueryBoundary q={review}>
        {(r) => (
          <Card style={{ padding: 0, overflow: 'hidden' }}>
            <SummaryRow label={t('total')} value={formatMoney(r.order.order_value_minor, r.order.currency)} />
            <SummaryRow label={t('tabNew')} value={matchingBundle?.option_key ?? '—'} last />
          </Card>
        )}
      </QueryBoundary>
      {matchingBundle ? (
        <Card style={{ gap: 8 }}>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
            <T style={{ fontFamily: fonts.textSemi, color: colors.accentInk }}>{matchingBundle.channel.toUpperCase()}</T>
            <Pill tone="neutral">{t('sandboxBadge')}</Pill>
          </View>
          <SummaryRow label={t('recipientEmail')} value={matchingBundle.recipient} />
          <SummaryRow label="Subject" value={matchingBundle.subject} last />
          <T style={{ color: colors.ink, fontSize: 14, lineHeight: 20 }}>{matchingBundle.body}</T>
        </Card>
      ) : bundleId ? (
        <QueryBoundary q={bundle}>{() => null}</QueryBoundary>
      ) : (
        <QueryBoundary q={orderBundles}>{() => null}</QueryBoundary>
      )}
      {stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      {!allowed ? <Banner tone="warn">{t('noPermission')}</Banner> : null}
      <CheckboxCard checked={checked} onPress={() => setChecked(!checked)} title={t('verified')} subtitle={t('approveBundleConsent')} />
      <Field label={t('passwordStepUp')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />
      <Banner tone="soft">{t('approvalOnlyNote')}</Banner>
      {approve.isError ? (
        <Banner tone="bad">
          {conflict ? t('conflict') : authError ? t('wrongCredentials') : t('errorGeneric')}
        </Banner>
      ) : null}
    </Screen>
  );
}

function MockApprove() {
  const { id, optionKey } = useLocalSearchParams<{ id: string; optionKey?: string }>();
  const { t } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const ev = useEvaluation(deal.data?.live_evaluation_id ?? null, id);
  const msgs = useMessages(id);
  const [checked, setChecked] = useState(false);
  const [password, setPassword] = useState('');
  const key = optionKey ?? ev.data?.recommended_option_key ?? 'as_is';
  const messages = (msgs.data?.items ?? []).filter((m) => m.identity.option.option_key === key);
  const option = (ev.data?.option_catalogue ?? ev.data?.ranked_candidates)?.find((o) => o.option_key === key);
  const send = useApproveAndSend(deal.data, ev.data?.id, key, messages, option?.parameters);
  const stale = deal.data?.is_stale || ev.data?.is_stale || messages.some((m) => m.is_stale);
  const blockers = messages.flatMap((m) => m.blockers);
  const allowed = canApprove(role) && canPrepareTerms(deal.data) && deal.data?.status === 'awaiting_approval';
  const conflict = send.error instanceof ApiError && send.error.status === 409;

  const ready = checked && password.length > 0 && messages.length > 0 && !stale && blockers.length === 0 && allowed && option?.hard_feasible === true;

  if (send.isSuccess) {
    return (
      <Screen title={t('sendTitle')} bar={<StickyBar><Button label={t('done')} onPress={() => router.replace({ pathname: '/deals/[id]/thread', params: { id } })} /></StickyBar>}>
        <View style={{ alignItems: 'center', gap: 12, paddingVertical: 40 }}>
          <SuccessCheck />
          <Heading title={t('sandboxSuccess')} centered />
          <Pill tone="neutral">{t('sandboxBadge')}</Pill>
        </View>
      </Screen>
    );
  }

  const bar = (
    <StickyBar>
      <Button label={t('approveSend')} busy={send.isPending} disabled={!ready} onPress={() => send.mutate(password)} />
    </StickyBar>
  );

  return (
    <Screen title={t('sendTitle')} back bar={bar} right={deal.data ? <OrderRef value={deal.data.public_ref} /> : undefined}>
      <Heading title={t('checkBeforeSend')} centered />
      <QueryBoundary q={deal}>
        {(d) => (
          <Card style={{ padding: 0, overflow: 'hidden' }}>
            <SummaryRow label={t('total')} value={formatMoney(d.order_value_minor, d.currency)} />
            <SummaryRow label={t('advance')} value={option ? formatPercent(option.parameters.deposit_pct) : '—'} hi last />
          </Card>
        )}
      </QueryBoundary>
      <QueryBoundary q={msgs}>
        {() =>
          messages.length === 0 ? (
            <Empty title={t('emptyGeneric')} icon="send" />
          ) : (
            <>
              <Banner tone="soft">{t('mockReply')}</Banner>
              {messages.map((m) => (
                <SmsBubble key={m.identity.message_id} label={t('smsPreview')} body={m.identity.body} />
              ))}
            </>
          )
        }
      </QueryBoundary>
      {stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      {blockers.map((b) => (
        <Banner key={b} tone="bad">{b}</Banner>
      ))}
      {!allowed ? <Banner tone="warn">{t('noPermission')}</Banner> : null}
      <CheckboxCard checked={checked} onPress={() => setChecked(!checked)} title={t('verified')} subtitle={t('verifiedSub')} />
      <Field label={t('passwordStepUp')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />
      <Banner tone="soft">{t('sandboxNote')}</Banner>
      {send.isError ? <Banner tone="bad">{conflict ? t('conflict') : send.error instanceof ApiError && send.error.code === 'STEP_UP_REQUIRED' ? t('wrongCredentials') : t('errorGeneric')}</Banner> : null}
    </Screen>
  );
}
