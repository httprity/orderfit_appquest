import { CompactAction } from '@/components/FinancialSummary';
import { OrderList, OrderRow } from '@/components/decision/kit';
import { StandaloneOrders } from '@/components/StandaloneOrders';
import { useRouter } from 'expo-router';

import { Empty, Pill, QueryBoundary, Screen } from '@/components/ui';
import { useCustomerNames } from '@/lib/api/names';
import { canWrite, useDeals, useEvaluation, useRole } from '@/lib/api/hooks';
import type { DealView } from '@/lib/api/screen-types';
import { config } from '@/lib/config';
import { formatDay, formatMoney, localDigits } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
import { useTx } from '@/lib/decision-text';
import { decisionVerdict } from '@/lib/order-decision';
import { dealStatus } from '@/lib/status';

export default function Orders() {
  return config.dataMode === 'mock' ? <MockOrders /> : <StandaloneOrders />;
}

function MockOrders() {
  const { t } = usePrefs();
  const router = useRouter();
  const q = useDeals();
  const role = useRole();
  const names = useCustomerNames();
  return (
    <Screen title={t('orders')} right={canWrite(role) ? <CompactAction primary icon="plus" label={t('newCheck')} onPress={() => router.push('/deals/new')} /> : undefined}>
      <Pill tone="neutral">{t('demoData')}</Pill>
      <QueryBoundary q={q}>
        {(p) =>
          p.items.length === 0 ? (
            <Empty title={t('emptyOrders')} sub={canWrite(role) ? t('emptyOrdersSub') : undefined} />
          ) : (
            <OrderList>
              {p.items.map((d) => <MockOrderRow key={d.id} deal={d} customer={names[d.inputs.customer_id ?? '']} />)}
            </OrderList>
          )
        }
      </QueryBoundary>
    </Screen>
  );
}

function MockOrderRow({ deal, customer }: { deal: DealView; customer?: string }) {
  const { t, lang } = usePrefs();
  const tx = useTx();
  const router = useRouter();
  const evaluation = useEvaluation(deal.live_evaluation_id, deal.id);
  const judged = deal.status !== 'committed' && deal.status !== 'closed' && !deal.is_stale && !evaluation.data?.is_stale;
  const verdict = judged ? decisionVerdict(evaluation.data?.decision) : null;
  const delivery = deal.inputs.delivery_date;
  return <OrderRow customer={customer || 'Customer'}
    line={[localDigits(formatMoney(deal.order_value_minor, deal.currency), lang), delivery ? tx('Delivery {date}', { date: formatDay(delivery, lang, true) }) : null].filter(Boolean).join(' · ')}
    verdict={verdict ?? (deal.status === 'committed' ? 'confirmed' : 'pending')}
    chipLabel={verdict ? undefined : t(dealStatus(deal.status).key)}
    onPress={() => router.push({ pathname: '/deals/[id]', params: { id: deal.id } })} />;
}
