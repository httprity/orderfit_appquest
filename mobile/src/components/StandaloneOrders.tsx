import { useRouter } from 'expo-router';

import { Banner, Button, Empty, List, Pill, QueryBoundary, Screen } from '@/components/ui';
import { CompactAction, LedgerRow } from '@/components/FinancialSummary';
import { canWrite, useOrders, useRole } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { formatMoney } from '@/lib/format';
import type { MobileOrderView } from '@/lib/api/orderfit';
import { usePrefs } from '@/lib/i18n';

function orderBadge(order: MobileOrderView) {
  if (order.status === 'accepted') return { tone: 'good', label: 'orderAccepted' } as const;
  switch (order.assessment_status) {
    case 'safe': return { tone: 'good', label: 'safe' } as const;
    case 'review': return { tone: 'warn', label: 'verdictWithheld' } as const;
    case 'adjust': return { tone: 'warn', label: 'verdictAcceptWithChanges' } as const;
    case 'unsafe':
    case 'not_safe': return { tone: 'bad', label: 'unsafe' } as const;
    default: return { tone: 'neutral', label: order.status === 'draft' ? 'orderDraft' : 'orderConfirmed' } as const;
  }
}

export function StandaloneOrders() {
  const { t } = usePrefs();
  const router = useRouter();
  const role = useRole();

  return (
    <Screen title={t('orders')} right={canWrite(role) ? <CompactAction primary icon="plus" label={t('newCheck')} onPress={() => router.push('/deals/new')} /> : undefined}>
      <OrderRegister />
    </Screen>
  );
}

export function OrderRegister({ preview = false, onSelect }: { preview?: boolean; onSelect?: (id: string) => void }) {
  const { t } = usePrefs();
  const router = useRouter();
  const drafts = useOrders();
  const names = useCustomerNames();
  const role = useRole();
  return (
    <QueryBoundary q={{ ...drafts, error: drafts.isFetchNextPageError ? null : drafts.error }}>
      {({ pages }) => {
        const items = preview ? pages[0].items.slice(0, 3) : pages.flatMap((page) => page.items);
        if (items.length === 0) return <Empty title={t('emptyOrders')} sub={canWrite(role) ? t('emptyOrdersSub') : undefined} />;
        return (
          <>
            <List>
              {items.map((draft) => {
                const badge = orderBadge(draft);
                return (
                <LedgerRow
                  key={draft.id}
                  title={names[draft.customer_id] || draft.public_ref}
                  subtitle={names[draft.customer_id] ? draft.public_ref : undefined}
                  initial={names[draft.customer_id]}
                  amount={formatMoney(draft.order_value_minor, draft.currency)}
                  status={<Pill tone={badge.tone}>{t(badge.label)}</Pill>}
                  onPress={() => onSelect ? onSelect(draft.id) : router.push({ pathname: '/deals/[id]', params: { id: draft.id } })}
                />
                );
              })}
            </List>
            {!preview && drafts.isFetchNextPageError ? <Banner tone="warn">{t('errorGeneric')}</Banner> : null}
            {!preview && drafts.hasNextPage ? (
              <Button label={t('loadMoreOrders')} busy={drafts.isFetchingNextPage} disabled={drafts.isFetching} onPress={() => void drafts.fetchNextPage()} />
            ) : null}
          </>
        );
      }}
    </QueryBoundary>
  );
}
