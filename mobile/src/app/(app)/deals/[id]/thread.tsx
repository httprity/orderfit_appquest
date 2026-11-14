import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';

import { Banner, Button, Empty, List, Pill, QueryBoundary, Row, Screen, Segmented, SmsBubble, StickyBar } from '@/components/ui';
import { canApprove, useDeal, useMessages, useRole } from '@/lib/api/hooks';
import { formatDay } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

type Filter = 'all' | 'needs' | 'failed';

export default function Thread() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { t, lang } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const deal = useDeal(id);
  const q = useMessages(id);
  const [f, setF] = useState<Filter>('all');

  const items = (q.data?.items ?? []).filter((m) => (f === 'all' ? true : f === 'needs' ? !m.reviewed : m.is_stale || m.blockers.length > 0));
  const st = deal.data ? dealStatus(deal.data.status) : null;
  const canSend = canApprove(role) && !!deal.data?.allowed_actions.includes('prepare_bundle');

  return (
    <Screen
      title={t('smsThread')}
      back
      bar={canSend ? <StickyBar><Button label={t('sendTerms')} onPress={() => router.push({ pathname: '/deals/[id]/approve', params: { id } })} /></StickyBar> : undefined}
    >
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
                  <SmsBubble label={t('smsPreview')} body={m.identity.body} />
                </List>
              ))}
              {items.some((m) => m.blockers.length > 0) ? <Banner tone="warn">{t('messageBlocked')}</Banner> : null}
            </>
          )
        }
      </QueryBoundary>
    </Screen>
  );
}
