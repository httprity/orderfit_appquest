import { Banner, Pill, Screen } from '@/components/ui';
import { canApprove, useRole } from '@/lib/api/hooks';
import { usePrefs } from '@/lib/i18n';

export default function Pay() {
  const { t } = usePrefs();
  const role = useRole();
  return (
    <Screen title={t('payTitle')} back>
      <Pill tone="neutral">{t('sandboxBadge')}</Pill>
      <Banner tone="soft">{t(canApprove(role) ? 'oneOffUnavailable' : 'readOnly')}</Banner>
    </Screen>
  );
}
