import { CompactAction, LedgerRow } from '@/components/FinancialSummary';
import { StandaloneOrders } from '@/components/StandaloneOrders';
import { useRouter } from 'expo-router';

import { Empty, List, Pill, QueryBoundary, Screen } from '@/components/ui';
import { useCustomerNames } from '@/lib/api/names';
import { canWrite, useDeals, useRole } from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';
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
              {p.items.map((d) => {
                const st = dealStatus(d.status);
                const who = names[d.inputs.customer_id ?? ''];
                return (
                  <LedgerRow key={d.id} title={who || d.public_ref} subtitle={who ? d.public_ref : undefined} initial={who} amount={formatMoney(d.order_value_minor, d.currency)} status={<Pill tone={st.tone}>{t(st.key)}</Pill>} onPress={() => router.push({ pathname: '/deals/[id]', params: { id: d.id } })} />
                );
              })}
            </List>
          )
        }
      </QueryBoundary>
    </Screen>
  );
}
