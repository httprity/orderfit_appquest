import { View } from 'react-native';

import { Icon, type IconName } from '@/components/Icon';
import { Card, QueryBoundary, Screen, Segmented, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useReserve } from '@/lib/api/hooks';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

function SettingsHeading({ title, subtitle, icon }: { title: string; subtitle: string; icon: IconName | 'language' }) {
  const { colors } = usePrefs();
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10, marginBottom: 11 }}>
      <View style={{ width: 34, height: 34, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.tealSoft }}>
        {icon === 'language'
          ? <T style={{ color: colors.teal, fontFamily: fonts.textBold, fontSize: 18 }}>অ</T>
          : <Icon name={icon} color={colors.teal} size={18} />}
      </View>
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
      <Card>
        <SettingsHeading title={t('language')} subtitle={t('languageSub')} icon="language" />
        <Segmented value={lang} onChange={setLang} items={[{ key: 'bn', label: 'বাংলা' }, { key: 'en', label: 'English' }]} />
      </Card>
      <Card>
        <SettingsHeading title={t('appearance')} subtitle={t('appearanceSub')} icon="signal" />
        <Segmented value={themePref} onChange={setThemePref} items={[{ key: 'system', label: t('system') }, { key: 'light', label: t('light') }, { key: 'dark', label: t('dark') }]} />
      </Card>
      <Card>
        <SettingsHeading title={t('defaultReserve')} subtitle={t('defaultReserveSub')} icon="shield" />
        <QueryBoundary q={reserve}>
          {(p) => (
            <View>
              <T fig style={{ fontFamily: fonts.figXBold, fontSize: 22, color: colors.tealDark }}>{formatMoney((p.items[0] as { reserve_minor?: string } | undefined)?.reserve_minor)}</T>
            </View>
          )}
        </QueryBoundary>
      </Card>
    </Screen>
  );
}
