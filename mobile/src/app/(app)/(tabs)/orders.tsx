import { CompactAction, LedgerRow } from '@/components/FinancialSummary';
import { StandaloneOrders } from '@/components/StandaloneOrders';
import { useRouter } from 'expo-router';

import { Empty, List, Pill, QueryBoundary, Screen } from '@/components/ui';
import { useCustomerNames } from '@/lib/api/names';
import { canWrite, useDeals, useEvaluation, useRole } from '@/lib/api/hooks';
import type { DealView } from '@/lib/api/screen-types';
import { config } from '@/lib/config';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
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
            <List>
              {p.items.map((d) => <MockOrderRow key={d.id} deal={d} customer={names[d.inputs.customer_id ?? '']} />)}
            </List>
          )
        }
      </QueryBoundary>
    </Screen>
  );
}

function MockOrderRow({ deal, customer }: { deal: DealView; customer?: string }) {
  const { t } = usePrefs();
  const router = useRouter();
  const evaluation = useEvaluation(deal.live_evaluation_id, deal.id);
  const judged = deal.status !== 'committed' && deal.status !== 'closed' && !deal.is_stale && !evaluation.data?.is_stale;
  const verdict = judged ? decisionVerdict(evaluation.data?.decision) : null;
  const status = verdict === 'safe' ? { tone: 'good', key: 'safe' } as const
    : verdict === 'adjust' ? { tone: 'warn', key: 'verdictAcceptWithChanges' } as const
      : verdict === 'risk' ? { tone: 'bad', key: 'unsafe' } as const : dealStatus(deal.status);
  return <LedgerRow title={customer || deal.public_ref} subtitle={customer ? deal.public_ref : undefined}
    initial={customer} amount={formatMoney(deal.order_value_minor, deal.currency)}
    status={<Pill tone={status.tone}>{t(status.key)}</Pill>}
    onPress={() => router.push({ pathname: '/deals/[id]', params: { id: deal.id } })} />;
}
