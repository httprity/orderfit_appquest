import { useRouter } from 'expo-router';

import { Empty, Screen } from '@/components/ui';
import { CompactAction } from '@/components/FinancialSummary';
import { OrderList, OrderRow, type ChipVerdict } from '@/components/decision/kit';
import { canWrite, useOrders, useRole } from '@/lib/api/hooks';
import { RegisterResults, RegisterSearch, useRegisterSearch } from '@/components/RegisterSearch';
import { formatDay, formatMoney, localDigits } from '@/lib/format';
import type { MobileOrderView } from '@/lib/api/orderfit';
import { usePrefs } from '@/lib/i18n';
import { useTx, type DecisionText } from '@/lib/decision-text';

/** The chip uses the same wording as the demo screens (VerdictChip's defaults) and only the API's own status. */
function orderBadge(order: MobileOrderView): { verdict: ChipVerdict; label?: DecisionText } {
  if (order.status === 'accepted') return { verdict: 'confirmed' };
  switch (order.assessment_status) {
    case 'safe': return { verdict: 'safe' };
    case 'review': return { verdict: 'pending', label: 'Needs review' };
    case 'adjust': return { verdict: 'adjust' };
    case 'unsafe':
    case 'not_safe': return { verdict: 'risk' };
    // No current assessment from the API: say so instead of implying a verdict.
    default: return { verdict: 'pending', label: order.status === 'draft' ? 'Awaiting confirmation' : undefined };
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
  const { t, lang } = usePrefs();
  const tx = useTx();
  const router = useRouter();
  const search = useRegisterSearch();
  const drafts = useOrders(search.query);
  const role = useRole();
  return (
    <>
      {!preview && <RegisterSearch label="searchOrders" search={search} />}
      <RegisterResults query={drafts} search={search} more="loadMoreOrders" preview={preview ? 6 : undefined}
        empty={<Empty title={t('emptyOrders')} sub={canWrite(role) ? t('emptyOrdersSub') : undefined} />}>
        {(items) => (
            <OrderList>
              {items.map((draft) => {
                const badge = orderBadge(draft);
                return (
                  <OrderRow
                    key={draft.id}
                    customer={draft.customer_name || tx('Customer')}
                    line={[draft.public_ref, localDigits(formatMoney(draft.order_value_minor, draft.currency), lang), draft.delivery_date ? tx('Delivery {date}', { date: formatDay(draft.delivery_date, lang, true) }) : null].filter(Boolean).join(' · ')}
                    verdict={badge.verdict}
                    chipLabel={badge.label ? tx(badge.label) : undefined}
                    onPress={() => onSelect ? onSelect(draft.id) : router.push({ pathname: '/deals/[id]', params: { id: draft.id } })}
                  />
                );
              })}
            </OrderList>
        )}
      </RegisterResults>
    </>
  );
}
