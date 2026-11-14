import { View } from 'react-native';

import { type IconName } from '@/components/Icon';
import { AccountCard } from '@/components/AccountCard';
import { Card, IconTile, QueryBoundary, Screen, Segmented, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useReserve } from '@/lib/api/hooks';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

function SettingsHeading({ title, subtitle, icon }: { title: string; subtitle: string; icon: IconName | 'language' }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 11 }}>
      <IconTile name={icon} />
      <View style={{ flex: 1 }}>
        <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{title}</T>
        <T style={{ color: colors.muted, fontSize: 12 }}>{subtitle}</T>
      </View>
    </View>
  );
}

export default function Settings() {
  const { t, lang, setLang, themePref, setThemePref, colors } = usePrefs();
  const reserve = useReserve();
  return (
    <Screen title={t('settings')} back>
      <AccountCard />
      <Card>
        <SettingsHeading title={t('language')} subtitle={t('languageSub')} icon="language" />
        <Segmented variant="tiles" value={lang} onChange={setLang} items={[{ key: 'bn', label: 'বাংলা' }, { key: 'en', label: 'English' }]} />
      </Card>
      <Card>
        <SettingsHeading title={t('appearance')} subtitle={t('appearanceSub')} icon="signal" />
        <Segmented variant="tiles" value={themePref} onChange={setThemePref} items={[{ key: 'system', label: t('system') }, { key: 'light', label: t('light') }, { key: 'dark', label: t('dark') }]} />
      </Card>
      <Card>
        <SettingsHeading title={t('defaultReserve')} subtitle={t('defaultReserveSub')} icon="shield" />
        <QueryBoundary q={reserve}>
          {(p) => (
            <View style={{ alignSelf: 'flex-start', borderRadius: 12, paddingHorizontal: 12, paddingVertical: 5, backgroundColor: colors.tealSoft }}>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 18, color: colors.tealDark }}>{formatMoney(p.items.find((item) => item.is_default)?.reserve_minor)}</T>
            </View>
          )}
        </QueryBoundary>
      </Card>
    </Screen>
  );
}
