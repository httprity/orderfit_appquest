import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';

import { Banner, Button, Empty, List, Pill, QueryBoundary, Row, Screen, Segmented, SmsBubble, StickyBar } from '@/components/ui';
import { canApprove, useDeal, useMockDispatch, usePreparation, useRole } from '@/lib/api/hooks';
import { formatDay } from '@/lib/format';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

type Filter = 'all' | 'needs' | 'failed';

export default function Thread() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, lang } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const q = usePreparation(id);
  const mockSentAt = useMockDispatch(id);
  const [f, setF] = useState<Filter>('all');

  const items = (q.data?.messages ?? []).filter((m) => (f === 'all' ? true : f === 'needs' ? !m.reviewed : m.is_stale || m.blockers.length > 0));
  const st = deal.data ? dealStatus(deal.data.status) : null;
  const canSend = canApprove(role) && !!deal.data?.allowed_actions.includes('prepare_bundle') && !deal.data.is_stale && q.data?.messages.some((m) => !m.is_stale && !m.blockers.length);

  return (
    <Screen
      title={t('smsThread')}
      back
      bar={canSend ? <StickyBar><Button label={t('sendTerms')} onPress={() => router.push({ pathname: '/deals/[id]/approve', params: { id } })} /></StickyBar> : undefined}
    >
      <Pill tone="neutral">{t('sandboxBadge')}</Pill>
      {config.dataMode === 'mock' ? <Banner tone="soft">{t('mockReply')}</Banner> : null}
      {st ? <Pill tone={st.tone}>{t(st.key)}</Pill> : null}
      <Segmented value={f} onChange={setF} items={[{ key: 'all', label: t('all') }, { key: 'needs', label: t('review') }, { key: 'failed', label: t('messageIssues') }]} />
      <QueryBoundary q={q}>
        {() =>
          items.length === 0 ? (
            <Empty title={t('emptyGeneric')} sub={t('smsThreadSub')} icon="send" />
          ) : (
            <>
              {items.map((m) => (
                <List key={m.identity.message_id}>
                  <Row
                    icon="send"
                    title={m.identity.recipient}
                    sub={formatDay(m.identity.created_at, lang)}
                    right={m.is_stale ? <Pill tone="warn">{t('stale')}</Pill> : m.identity.sandbox ? <Pill tone="neutral">{t('sandboxBadge')}</Pill> : undefined}
                  />
                  <SmsBubble label={t('messagePreview')} body={m.identity.body} />
                </List>
              ))}
              {items.some((m) => m.blockers.length > 0) ? <Banner tone="warn">{t('messageBlocked')}</Banner> : null}
            </>
          )
        }
      </QueryBoundary>
      {mockSentAt ? <Row icon="check" title={t('sandboxSuccess')} sub={formatDay(mockSentAt, lang, true)} /> : null}
      {q.data?.operations.filter((operation) => operation.kind === 'execute' || operation.kind === 'reply').map((operation) => (
        <Row key={operation.operation_id} icon={operation.kind === 'execute' ? 'send' : 'message'}
          title={t(operation.kind === 'execute' ? 'sandboxDispatch' : 'replyReview')}
          sub={formatDay(operation.finished_at ?? operation.queued_at, lang, true)}
          right={<Pill tone={operation.status === 'failed' ? 'bad' : 'neutral'}>{t(operation.status === 'succeeded' ? 'done' : operation.status === 'failed' ? 'failed' : operation.status === 'cancelled' ? 'cancel' : 'computing')}</Pill>} />
      ))}
      {q.data?.replies.map((reply) => (
        <List key={reply.id}>
          <Row icon="message" title={t('buyerReply')} right={<Pill tone="neutral">{t(reply.reviewed ? 'reviewed' : 'review')}</Pill>} />
          <SmsBubble label={t('buyerReply')} body={reply.body} />
        </List>
      ))}
    </Screen>
  );
}
