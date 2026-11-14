import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, View } from 'react-native';

import { SuccessCheck } from '@/components/SuccessCheck';
import { config } from '@/lib/config';
import { Icon } from '@/components/Icon';
import { Banner, Button, Card, Empty, Field, Pill, QueryBoundary, Screen, SmsBubble, StickyBar, SummaryRow, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canApprove, canPrepareTerms, useApproveAndSend, useDeal, useEvaluation, useMessages, useRole } from '@/lib/api/hooks';
import { ApiError } from '@/lib/api/client';
import { formatMoney, formatPercent } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Approve() {
  const { id, optionKey } = useLocalSearchParams<{ id: string; optionKey?: string }>();
  const { t, colors } = usePrefs();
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
  const allowed = canApprove(role) && canPrepareTerms(deal.data) && (config.dataMode === 'live' || deal.data?.status === 'awaiting_approval');
  const conflict = send.error instanceof ApiError && send.error.status === 409;

  const ready = checked && password.length > 0 && messages.length > 0 && !stale && blockers.length === 0 && allowed && option?.hard_feasible === true;

  if (send.isSuccess) {
    return (
      <Screen title={t('sendTitle')} bar={<StickyBar><Button label={t('done')} onPress={() => router.replace({ pathname: '/deals/[id]/thread', params: { id } })} /></StickyBar>}>
        <View style={{ alignItems: 'center', gap: 12, paddingVertical: 40 }}>
          <SuccessCheck />
          <T style={{ fontFamily: fonts.textBold, fontSize: 20 }}>{t('sandboxSuccess')}</T>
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
    <Screen title={t('sendTitle')} back bar={bar}>
      <T style={{ fontFamily: fonts.textBold, fontSize: 20 }}>{t('checkBeforeSend')}</T>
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
              {config.dataMode === 'mock' ? <Banner tone="soft">{t('mockReply')}</Banner> : null}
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
      <Pressable accessibilityRole="checkbox" accessibilityState={{ checked }} onPress={() => setChecked(!checked)} style={{ minHeight: 48, flexDirection: 'row', gap: 10, alignItems: 'center' }}>
        <View style={{ width: 24, height: 24, borderRadius: 7, borderWidth: 1.5, borderColor: colors.teal, backgroundColor: checked ? colors.teal : 'transparent', alignItems: 'center', justifyContent: 'center' }}>
          {checked ? <Icon name="check" size={16} color={colors.onTeal} /> : null}
        </View>
        <View style={{ flex: 1 }}>
          <T style={{ fontFamily: fonts.textBold }}>{t('verified')}</T>
          <T style={{ color: colors.muted, fontSize: 12 }}>{t('verifiedSub')}</T>
        </View>
      </Pressable>
      <Field label={t('passwordStepUp')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />
      <Banner tone="soft">{t('sandboxNote')}</Banner>
      {send.isError ? <Banner tone="bad">{conflict ? t('conflict') : send.error instanceof ApiError && send.error.code === 'STEP_UP_REQUIRED' ? t('wrongCredentials') : t('errorGeneric')}</Banner> : null}
    </Screen>
  );
}
