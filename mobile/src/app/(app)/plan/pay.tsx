import { View } from 'react-native';

import { Banner, Card, Heading, IconTile, Pill, Screen } from '@/components/ui';
import { canApprove, useRole } from '@/lib/api/hooks';
import { usePrefs } from '@/lib/i18n';

export default function Pay() {
  const { t } = usePrefs();
  const role = useRole();
  return (
    <Screen title={t('payTitle')} back>
      <Card style={{ gap: 12 }}>
        <View style={{ alignItems: 'center', gap: 8 }}>
          <IconTile name="wallet" size={52} />
          <Heading title={t('payTitle')} subtitle={canApprove(role) ? t('paySub') : undefined} centered />
          <Pill tone="neutral">{t('sandboxBadge')}</Pill>
        </View>
        <Banner tone="soft">{t(canApprove(role) ? 'oneOffUnavailable' : 'readOnly')}</Banner>
      </Card>
    </Screen>
  );
}
