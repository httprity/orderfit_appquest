import { useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Heading, IconTile, List, Pill, Row, Screen } from '@/components/ui';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';
import { roleKey } from '@/lib/status';

export default function SelectBusiness() {
  const { t } = usePrefs();
  const { state, selectBusiness, signOut } = useSession();
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const memberships = state.status === 'select-business' ? state.memberships : [];

  function choose(businessId: string) {
    setError(null);
    try {
      selectBusiness(businessId);
    } catch {
      setError(t('errorGeneric'));
    }
  }

  async function submitSignOut() {
    setSigningOut(true);
    try {
      await signOut();
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <Screen title={t('selectBusiness')}>
      <View style={{ gap: 8, alignItems: 'center' }}>
        <IconTile name="store" size={56} />
        <Heading title={t('selectBusiness')} subtitle={t('selectBusinessSub')} centered />
      </View>
      <List>
        {memberships.map((m) => (
          <Row
            key={m.business_id}
            icon="store"
            title={m.business_id}
            right={<Pill tone="good">{t(roleKey(m.role))}</Pill>}
            onPress={() => choose(m.business_id)}
          />
        ))}
      </List>
      {error ? <Banner tone="bad">{error}</Banner> : null}
      <Button variant="outline" tone="danger" label={t('signOut')} busy={signingOut} onPress={() => void submitSignOut()} />
    </Screen>
  );
}
