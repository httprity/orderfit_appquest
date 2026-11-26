import { useRouter } from 'expo-router';

import { Banner, Button, Empty, Fab, List, Pill, QueryBoundary, Row, Screen } from '@/components/ui';
import { canWrite, useOrders, useRole } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export function StandaloneOrders() {
  const { t } = usePrefs();
  const router = useRouter();
  const drafts = useOrders();
  const names = useCustomerNames();
  const role = useRole();

  return (
    <Screen title={t('orders')} fab={canWrite(role) ? <Fab label={t('newCheck')} onPress={() => router.push('/deals/new')} /> : undefined}>
      <QueryBoundary q={{ ...drafts, error: drafts.isFetchNextPageError ? null : drafts.error }}>
        {({ pages }) => {
          const items = pages.flatMap((page) => page.items);
          if (items.length === 0) return <Empty title={t('emptyOrders')} sub={t('emptyOrdersSub')} />;
          return (
            <>
              <List>
                {items.map((draft) => (
                  <Row
                    key={draft.id}
                    icon="receipt"
                    title={[draft.public_ref, names[draft.customer_id]].filter(Boolean).join(' · ')}
                    sub={formatMoney(draft.order_value_minor, draft.currency)}
                    right={<Pill tone={draft.status === 'draft' ? 'neutral' : 'good'}>{t(draft.status === 'accepted' ? 'orderAccepted' : draft.status === 'confirmed' ? 'orderConfirmed' : 'orderDraft')}</Pill>}
                    onPress={() => router.push({ pathname: '/deals/[id]', params: { id: draft.id } })}
                  />
                ))}
              </List>
              {drafts.isFetchNextPageError ? <Banner tone="warn">{t('errorGeneric')}</Banner> : null}
              {drafts.hasNextPage ? (
                <Button label={t('loadMoreOrders')} busy={drafts.isFetchingNextPage} disabled={drafts.isFetching} onPress={() => void drafts.fetchNextPage()} />
              ) : null}
            </>
          );
        }}
      </QueryBoundary>
    </Screen>
  );
}
