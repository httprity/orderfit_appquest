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
  useMessages,
  useMobileBundle,
  useRole,
  useStandaloneOrderReview,
} from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { formatMoney, formatPercent } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Approve() {
  if (config.dataMode !== 'mock') return <LiveApprove />;
  return <MockApprove />;
}

function LiveApprove() {
  const { id, bundleId } = useLocalSearchParams<{ id: string; bundleId?: string }>();
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const review = useStandaloneOrderReview(id);
  const bundle = useMobileBundle(bundleId);
  const approve = useApproveMobileBundle(id, bundle.data);
  const [checked, setChecked] = useState(false);
  const [password, setPassword] = useState('');
  const [nowMs, setNowMs] = useState(() => Date.now());
  const expiresAt = bundle.data?.expires_at;

  useEffect(() => {
    if (!expiresAt) return;
    const msLeft = new Date(expiresAt).getTime() - Date.now();
    const delay = msLeft <= 0 ? 0 : Math.min(msLeft + 50, 2_147_483_647);
    const timer = setTimeout(() => setNowMs(Date.now()), delay);
    return () => clearTimeout(timer);
  }, [expiresAt]);

  const approval = approve.data ?? bundle.data?.approval ?? null;
  const expired = !!bundle.data && new Date(bundle.data.expires_at).getTime() <= nowMs;
  const stale = !!review.data?.is_stale || !!bundle.data?.is_stale || expired;
  const allowed = canApprove(role);
  const ready = checked && password.length > 0 && !!bundle.data && !stale && allowed && !approval;

  if (approval && bundle.data) {
    return (
      <Screen
        title={t('sendTitle')}
        bar={
          <StickyBar>
            <Button label={t('done')} onPress={() => router.replace({ pathname: '/deals/[id]', params: { id } })} />
          </StickyBar>
        }
      >
        <View style={{ alignItems: 'center', gap: 12, paddingVertical: 24 }}>
          <SuccessCheck />
          <Heading title={t('orderConfirmed')} centered />
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Pill tone="neutral">{t('sandboxBadge')}</Pill>
            <Pill tone="neutral">{bundle.data.channel.toUpperCase()}</Pill>
          </View>
        </View>
        <Card style={{ gap: 8 }}>
          <SummaryRow label={t('recipientEmail')} value={bundle.data.recipient} />
          <SummaryRow label="Subject" value={bundle.data.subject} />
          <SummaryRow label="Approval" value={approval.decision.toUpperCase()} last />
          <T style={{ color: colors.ink, fontSize: 14, lineHeight: 20 }}>{bundle.data.body}</T>
        </Card>
      </Screen>
    );
  }

  const bar = (
    <StickyBar>
      <Button
        label={t('approveSend')}
        busy={approve.isPending}
        disabled={!ready}
        onPress={() => approve.mutate(password)}
      />
    </StickyBar>
  );

  const authError =
    approve.error instanceof ApiError &&
    (approve.error.status === 401 || approve.error.code === 'INVALID_CREDENTIALS' || approve.error.code === 'STEP_UP_INVALID');
  const conflict = approve.error instanceof ApiError && approve.error.status === 409;

  return (
    <Screen
      title={t('sendTitle')}
      back
      bar={bar}
      right={review.data ? <OrderRef value={review.data.order.public_ref} /> : undefined}
    >
      <Heading title={t('checkBeforeSend')} centered />
      <QueryBoundary q={review}>
        {(r) => (
          <Card style={{ padding: 0, overflow: 'hidden' }}>
            <SummaryRow label={t('total')} value={formatMoney(r.order.order_value_minor, r.order.currency)} />
            <SummaryRow label={t('tabNew')} value={bundle.data?.option_key ?? '—'} last />
          </Card>
        )}
      </QueryBoundary>
      <QueryBoundary q={bundle}>
        {(b) => (
          <Card style={{ gap: 8 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }}>
              <T style={{ fontFamily: fonts.textSemi, color: colors.tealDark }}>{b.channel.toUpperCase()}</T>
              <Pill tone="neutral">{t('sandboxBadge')}</Pill>
            </View>
            <SummaryRow label={t('recipientEmail')} value={b.recipient} />
            <SummaryRow label="Subject" value={b.subject} last />
            <T style={{ color: colors.ink, fontSize: 14, lineHeight: 20 }}>{b.body}</T>
          </Card>
        )}
      </QueryBoundary>
      {stale ? <Banner tone="warn">{t('stale')}</Banner> : null}
      {!allowed ? <Banner tone="warn">{t('noPermission')}</Banner> : null}
      <CheckboxCard checked={checked} onPress={() => setChecked(!checked)} title={t('verified')} subtitle={t('verifiedSub')} />
      <Field label={t('passwordStepUp')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />
      <Banner tone="soft">{t('sandboxNote')}</Banner>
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
