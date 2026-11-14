import { View } from 'react-native';

import { Card, QueryBoundary, Screen, Segmented, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { useReserve } from '@/lib/api/hooks';
import { formatMoney } from '@/lib/format';
import { usePrefs } from '@/lib/i18n';

export default function Settings() {
  const { t, lang, setLang, themePref, setThemePref, colors } = usePrefs();
  const reserve = useReserve();
  return (
    <Screen title={t('settings')} back>
      <Card>
        <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('language')}</T>
        <T style={{ color: colors.muted, marginBottom: 10 }}>{t('languageSub')}</T>
        <Segmented value={lang} onChange={setLang} items={[{ key: 'bn', label: 'বাংলা' }, { key: 'en', label: 'English' }]} />
      </Card>
      <Card>
        <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('appearance')}</T>
        <T style={{ color: colors.muted, marginBottom: 10 }}>{t('appearanceSub')}</T>
        <Segmented value={themePref} onChange={setThemePref} items={[{ key: 'system', label: t('system') }, { key: 'light', label: t('light') }, { key: 'dark', label: t('dark') }]} />
      </Card>
      <Card>
        <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('defaultReserve')}</T>
        <T style={{ color: colors.muted, marginBottom: 8 }}>{t('defaultReserveSub')}</T>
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
