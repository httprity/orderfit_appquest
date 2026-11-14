import { useRouter } from 'expo-router';
import { AccountCard } from '@/components/AccountCard';
import { Button, List, Pill, Row, Screen, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { canAudit, useRole } from '@/lib/api/hooks';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

export default function More() {
  const { t, colors } = usePrefs();
  const router = useRouter();
  const role = useRole();
  const { signOut } = useSession();
  return (
    <Screen title={t('more')}>
      <AccountCard />
      <T style={{ color: colors.muted, fontFamily: fonts.textBold, fontSize: 12 }}>{t('settings')}</T>
      <List>
        <Row icon="phone" title={t('yourPlan')} right={<Pill tone="neutral">{t('sandboxBadge')}</Pill>} onPress={() => router.push('/plan')} />
        <Row icon="message" title={t('messages')} sub={t('messagesOverview')} onPress={() => router.push('/more/messages')} />
        <Row icon="language" title={t('settings')} sub={t('languageSub')} onPress={() => router.push('/more/settings')} />
      </List>
      <T style={{ color: colors.muted, fontFamily: fonts.textBold, fontSize: 12 }}>{t('records')}</T>
      <List>
        {(['customers', 'payees', 'offers', 'members', 'audit', 'notifications'] as const).filter((k) => (k !== 'audit' || canAudit(role)) && (k !== 'members' || role === 'owner')).map((k) => (
          <Row key={k} icon="list" title={t(k)} onPress={() => router.push({ pathname: '/more/[kind]', params: { kind: k } })} />
        ))}
        <Row icon="info" title={t('designSystem')} onPress={() => router.push('/more/design')} />
      </List>
      <Button variant="outline" tone="danger" label={t('signOut')} onPress={() => void signOut()} />
    </Screen>
  );
}
