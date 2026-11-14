import { Banner, Pill, Screen, T } from '@/components/ui';
import { canApprove, useRole } from '@/lib/api/hooks';
import { usePrefs } from '@/lib/i18n';

export default function Pay() {
  const { t, colors } = usePrefs();
  const role = useRole();
  return (
    <Screen title={t('payTitle')} back>
      <Pill tone="neutral">{t('sandboxBadge')}</Pill>
      {canApprove(role) ? <>
        <T style={{ color: colors.muted }}>{t('paySub')}</T>
        <Banner tone="soft">{t('oneOffUnavailable')}</Banner>
      </> : <Banner tone="soft">{t('readOnly')}</Banner>}
    </Screen>
  );
}
