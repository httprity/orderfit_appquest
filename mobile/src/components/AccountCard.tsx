import { View } from 'react-native';

import { Icon } from '@/components/Icon';
import { Card, Pill, T } from '@/components/ui';
import { fonts, light } from '@/constants/theme';
import { useRole } from '@/lib/api/hooks';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';
import { roleKey } from '@/lib/status';

export function AccountCard() {
  const { t } = usePrefs();
  const { state } = useSession();
  const role = useRole();
  const email = state.status === 'signed-in' ? state.email : '';

  return (
    <Card style={{ backgroundColor: light.ink, borderColor: light.ink, gap: 11, flexDirection: 'row', alignItems: 'center' }}>
      <View style={{ width: 44, height: 44, borderRadius: 12, backgroundColor: light.teal, alignItems: 'center', justifyContent: 'center' }}>
        <Icon name="user" color="white" size={22} />
      </View>
      <View style={{ flex: 1, minWidth: 0, gap: 5 }}>
        <T style={{ color: '#fff', fontFamily: fonts.textBold, fontSize: 16 }}>{email}</T>
        <Pill tone="good">{t(roleKey(role))}</Pill>
      </View>
    </Card>
  );
}
