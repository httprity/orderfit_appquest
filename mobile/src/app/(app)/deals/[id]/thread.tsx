import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Card, Empty, Field, IconTile, List, Pill, QueryBoundary, Row, Screen, Segmented, SmsBubble, StickyBar, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { isFeatureAvailable } from '@/lib/api/availability';
import { canApprove, canPrepare, canPrepareTerms, useDeal, useMockDispatch, usePreparation, useReplyWorkflow, useRole } from '@/lib/api/hooks';
import { formatDay } from '@/lib/format';
import { ApiError, newIdempotencyKey } from '@/lib/api/client';
import type { PreparedMessage, ReplyView } from '@/lib/api/generated-api';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

type Filter = 'all' | 'needs' | 'failed';

export default function Thread() {
  const { t } = usePrefs();
  if (!isFeatureAvailable('buyerReplies', config.dataMode)) {
    return (
      <Screen title={t('smsThread')} back>
        <Banner tone="soft">{t('messagesUnavailable')}</Banner>
      </Screen>
    );
  }
  return <MockThread />;
}

function MockThread() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, lang, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const q = usePreparation(id);
  const mockSentAt = useMockDispatch(id);
  const replyCommand = useReplyWorkflow(deal.data);
  const [message, setMessage] = useState<PreparedMessage | null>(null);
  const [replyText, setReplyText] = useState('');
  const [review, setReview] = useState<ReplyView | null>(null);
  const [candidateIds, setCandidateIds] = useState<string[]>([]);
  const [reason, setReason] = useState('');
  const attempt = useRef<{ body: string; key: string } | null>(null);
  function keyFor(body: string) {
    if (attempt.current?.body !== body) attempt.current = { body, key: newIdempotencyKey() };
    return attempt.current.key;
  }
  const canRecord = config.dataMode === 'live' && canPrepare(role) && deal.data?.status === 'awaiting_reply';
  const [f, setF] = useState<Filter>('all');

  const items = (q.data?.messages ?? []).filter((m) => (f === 'all' ? true : f === 'needs' ? !m.reviewed : m.is_stale || m.blockers.length > 0));
  const st = deal.data ? dealStatus(deal.data.status) : null;
  const canSend = canApprove(role) && canPrepareTerms(deal.data) && (config.dataMode === 'live' || !mockSentAt) && q.data?.messages.some((m) => !m.is_stale && !m.blockers.length);

  return (
    <Screen
      title={t('smsThread')}
      back
      bar={canSend ? <StickyBar><Button label={t('sendTerms')} onPress={() => router.push({ pathname: '/deals/[id]/approve', params: { id } })} /></StickyBar> : undefined}
    >
      <Card style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
        <IconTile name="message" size={42} />
        <View style={{ flex: 1, gap: 5 }}>
          <T style={{ fontFamily: fonts.textBold }}>{deal.data?.public_ref ?? t('messages')}</T>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 5 }}>
            <Pill tone="neutral">{t('sandboxBadge')}</Pill>
            {st ? <Pill tone={st.tone}>{t(st.key)}</Pill> : null}
          </View>
        </View>
      </Card>
      {config.dataMode === 'mock' ? <Banner tone="soft">{t('mockReply')}</Banner> : null}
      <Segmented variant="filters" value={f} onChange={setF} items={[{ key: 'all', label: t('all') }, { key: 'needs', label: t('review') }, { key: 'failed', label: t('messageIssues') }]} />
      <QueryBoundary q={q}>
        {() =>
          items.length === 0 ? (
            <Empty title={t('emptyGeneric')} sub={t('smsThreadSub')} icon="send" />
          ) : (
            <>
              {items.map((m) => (
                <Card key={m.identity.message_id} style={{ gap: 9, padding: 10 }}>
                  <View style={{ alignSelf: 'center' }}><Pill tone="neutral">{formatDay(m.identity.created_at, lang, true)}</Pill></View>
                  <Row
                    icon="send"
                    title={m.identity.recipient}
                    right={m.is_stale ? <Pill tone="warn">{t('stale')}</Pill> : m.identity.sandbox ? <Pill tone="neutral">{t('sandboxBadge')}</Pill> : undefined}
                  />
                  <SmsBubble label={t('messagePreview')} body={m.identity.body} />
                  {canRecord && !m.is_stale && m.reviewed ? <Button variant="outline" label={t('recordReply')} onPress={() => { setMessage(m); setReview(null); }} /> : null}
                </Card>
              ))}
              {items.some((m) => m.blockers.length > 0) ? <Banner tone="warn">{t('messageBlocked')}</Banner> : null}
            </>
          )
        }
      </QueryBoundary>
      {canRecord && message ? <Card style={{ gap: 8 }}>
        <Field label={t('buyerReply')} multiline value={replyText} onChangeText={setReplyText} />
        <Button label={t('recordReply')} busy={replyCommand.isPending} disabled={!replyText.trim()} onPress={() => {
          const body = replyText.trim();
          replyCommand.mutate({ kind: 'intake', message, body, key: keyFor(JSON.stringify([message.identity.message_id, body])) }, { onSuccess: () => { setMessage(null); setReplyText(''); } });
        }} />
      </Card> : null}
      {replyCommand.error ? <Banner tone="bad">{t(replyCommand.error instanceof ApiError && replyCommand.error.status === 409 ? 'conflict' : 'errorGeneric')}</Banner> : null}
      {mockSentAt ? (
        <Card tone="soft" style={{ flexDirection: 'row', gap: 10, alignItems: 'center' }}>
          <IconTile name="check" />
          <View style={{ flex: 1 }}>
            <T style={{ fontFamily: fonts.textBold, color: colors.accentInk }}>{t('sandboxSuccess')}</T>
            <T style={{ color: colors.muted, fontSize: 12 }}>{formatDay(mockSentAt, lang, true)}</T>
          </View>
        </Card>
      ) : null}
      {q.data?.operations.filter((operation) => operation.kind === 'execute' || operation.kind === 'reply').map((operation) => (
        <Row key={operation.operation_id} icon={operation.kind === 'execute' ? 'send' : 'message'}
          title={t(operation.kind === 'execute' ? 'sandboxDispatch' : 'replyReview')}
          sub={formatDay(operation.finished_at ?? operation.queued_at, lang, true)}
          right={<Pill tone={operation.status === 'failed' ? 'bad' : 'neutral'}>{t(operation.status === 'succeeded' ? 'done' : operation.status === 'failed' ? 'failed' : operation.status === 'cancelled' ? 'cancel' : 'computing')}</Pill>} />
      ))}
      {q.data?.replies.map((reply) => (
        <List key={reply.id}>
          <Row icon="message" title={t('buyerReply')} right={<Pill tone="neutral">{t(reply.reviewed ? 'reviewed' : 'review')}</Pill>} />
          <SmsBubble label={t('buyerReply')} body={reply.body} incoming />
          {canPrepare(role) && !reply.reviewed && config.dataMode === 'live' ? <Button variant="outline" label={t('replyReview')} onPress={() => { setReview(reply); setMessage(null); setCandidateIds([]); setReason(''); }} /> : null}
        </List>
      ))}
      {review ? <Card style={{ gap: 8 }}>
        {review.candidates.map((candidate) => <Button key={candidate.id} label={candidate.quote || candidate.value} variant={candidateIds.includes(candidate.id) ? 'primary' : 'outline'} onPress={() => setCandidateIds((ids) => ids.includes(candidate.id) ? ids.filter((id) => id !== candidate.id) : [...ids, candidate.id])} />)}
        <Field label={t('reviewReason')} multiline value={reason} onChangeText={setReason} />
        {(['apply', 'reject'] as const).map((decision) => <Button key={decision} variant={decision === 'apply' ? 'primary' : 'outline'} label={t(decision === 'apply' ? 'applyForReview' : 'keepReplyOnly')}
          busy={replyCommand.isPending} disabled={!reason.trim() || (decision === 'apply' && (!candidateIds.length || review.bank_change || review.injection_flagged))}
          onPress={() => {
            const selected = decision === 'apply' ? candidateIds : [];
            const body = JSON.stringify([review.id, decision, selected, reason.trim(), deal.data?.version]);
            replyCommand.mutate({ kind: 'review', replyId: review.id, decision, candidateIds: selected, reason: reason.trim(), key: keyFor(body) }, { onSuccess: () => { setReview(null); if (decision === 'apply') router.replace({ pathname: '/deals/[id]', params: { id } }); } });
          }} />)}
      </Card> : null}
    </Screen>
  );
}
