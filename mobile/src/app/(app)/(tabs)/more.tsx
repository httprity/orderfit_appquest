import { useRouter } from 'expo-router';
import { useState } from 'react';
import { AccountCard } from '@/components/AccountCard';
import { Banner, Button, Heading, List, Pill, Row, Screen } from '@/components/ui';
import type { IconName } from '@/components/Icon';
import { canAudit, useRole } from '@/lib/api/hooks';
import { isFeatureAvailable } from '@/lib/api/availability';
import { config } from '@/lib/config';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

const recordIcons = { customers: 'user', payees: 'store', offers: 'wallet', members: 'user', audit: 'list' } as const satisfies Record<string, IconName>;

export default function More() {
  const { t } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const { state, signOut, switchBusiness } = useSession();
  const [signingOut, setSigningOut] = useState(false);
  const [signOutFailed, setSignOutFailed] = useState(false);
  const canSwitchBusiness = state.status === 'signed-in' && state.memberships.length > 1;

  async function submitSignOut() {
    setSigningOut(true);
    setSignOutFailed(false);
    try {
      await signOut();
    } catch {
      setSignOutFailed(true);
    } finally {
      setSigningOut(false);
    }
  }
  return (
    <Screen title={t('more')}>
      <AccountCard />
      <List>
        {canSwitchBusiness ? (
          <Row icon="store" title={t('switchBusiness')} onPress={switchBusiness} />
        ) : null}
        <Row icon="wallet" title="Currency converter" onPress={() => router.push('/more/currency')} />
        {isFeatureAvailable('consultations', config.dataMode) ? (
          <Row icon="user" title="My Consultations" onPress={() => router.push('/more/consultations')} />
        ) : null}
        <Row icon="language" title={t('settings')} sub={t('settingsContents')} onPress={() => router.push('/more/settings')} />
        <Row icon="phone" title={t('yourPlan')} right={config.dataMode === 'mock' ? <Pill tone="neutral">{t('sandboxBadge')}</Pill> : undefined} onPress={() => router.push('/plan')} />
      </List>
      <Heading title={t('records')} />
      <List>
        {(['customers', 'payees', 'offers', 'members', 'audit'] as const).filter((k) => (k !== 'audit' || canAudit(role)) && (k !== 'members' || role === 'owner')).map((k) => (
          <Row key={k} icon={recordIcons[k]} title={t(k)} right={!isFeatureAvailable(k, config.dataMode) ? <Pill tone="neutral">{t('unavailableBadge')}</Pill> : undefined} onPress={() => router.push({ pathname: '/more/[kind]', params: { kind: k } })} />
        ))}
      </List>
      <Heading title={t('communications')} />
      <List>
        <Row icon="message" title={t('messages')} sub={t('messagesOverview')} right={!isFeatureAvailable('messageThreads', config.dataMode) ? <Pill tone="neutral">{t('unavailableBadge')}</Pill> : undefined} onPress={() => router.push('/more/messages')} />
        <Row icon="alert" title={t('notifications')} right={!isFeatureAvailable('notifications', config.dataMode) ? <Pill tone="neutral">{t('unavailableBadge')}</Pill> : undefined} onPress={() => router.push('/more/notifications')} />
      </List>
      {signOutFailed ? <Banner tone="bad">{t('errorGeneric')}</Banner> : null}
      <Button variant="outline" tone="danger" label={t('signOut')} busy={signingOut} onPress={() => void submitSignOut()} />
    </Screen>
  );
}
