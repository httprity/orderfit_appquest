import { useRouter } from 'expo-router';
import { View } from 'react-native';

import { Banner, Empty, Heading, List, Pill, QueryBoundary, Row, Screen } from '@/components/ui';
import { isFeatureAvailable } from '@/lib/api/availability';
import { useDeals } from '@/lib/api/hooks';
import { useCustomerNames } from '@/lib/api/names';
import { config } from '@/lib/config';
import { usePrefs } from '@/lib/i18n';
import { dealStatus } from '@/lib/status';

export default function Messages() {
  const { t } = usePrefs();
  if (!isFeatureAvailable('messageThreads', config.dataMode)) {
    return (
      <Screen title={t('messages')} back>
        <Heading title={t('smsThread')} subtitle={t('smsThreadSub')} />
        <Banner tone="soft">{t('messagesUnavailable')}</Banner>
      </Screen>
    );
  }
  return <MockMessages />;
}

function MockMessages() {
  const { t } = usePrefs();
  const router = useRouter();
  const deals = useDeals();
  const names = useCustomerNames();
  return (
    <Screen title={t('messages')} back>
      <Heading title={t('smsThread')} subtitle={t('smsThreadSub')} />
      <QueryBoundary q={deals}>{({ items }) => items.length === 0 ? <Empty title={t('emptyOrders')} /> : (
        <View style={{ gap: 9 }}>
          {items.map((order) => {
            const customer = names[order.inputs.customer_id ?? ''];
            const status = dealStatus(order.status);
            return (
              <List key={order.id}>
                <Row icon="message" title={customer ?? order.public_ref} sub={customer ? order.public_ref : undefined}
                  right={<Pill tone={status.tone}>{t(status.key)}</Pill>}
                  onPress={() => router.push({ pathname: '/deals/[id]/thread', params: { id: order.id } })} />
              </List>
            );
          })}
        </View>
      )}</QueryBoundary>
    </Screen>
  );
}
