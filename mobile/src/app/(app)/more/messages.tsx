import { useRouter } from 'expo-router';

import { Empty, List, QueryBoundary, Row, Screen } from '@/components/ui';
import { useDeals } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { usePrefs } from '@/lib/i18n';

export default function Messages() {
  const { t } = usePrefs();
  const router = useRouter();
  const deals = useDeals();
  const names = useCustomerNames();
  return (
    <Screen title={t('messages')} back>
      <QueryBoundary q={deals}>{({ items }) => items.length === 0 ? <Empty title={t('emptyOrders')} /> : (
        <List>
          {items.map((order) => <Row key={order.id} icon="message" title={order.public_ref} sub={names[order.inputs.customer_id ?? '']}
            onPress={() => router.push({ pathname: '/deals/[id]/thread', params: { id: order.id } })} />)}
        </List>
      )}</QueryBoundary>
    </Screen>
  );
}
