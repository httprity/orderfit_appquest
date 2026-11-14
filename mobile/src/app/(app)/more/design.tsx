import { useState } from 'react';
import { View } from 'react-native';

import { Button, Card, Pill, Screen, Sheet, SmsBubble, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { usePrefs } from '@/lib/i18n';

export default function DesignSystem() {
  const { colors, t } = usePrefs();
  const [preview, setPreview] = useState(false);
  const swatches = ['teal', 'tealDark', 'tealSoft', 'paper', 'ink', 'muted', 'line', 'red', 'amber', 'green'] as const;
  return (
    <Screen title={t('designSystem')} back>
      <Card>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {swatches.map((k) => (
            <View key={k} style={{ width: 62, gap: 4 }}>
              <View style={{ height: 36, borderRadius: 10, backgroundColor: colors[k], borderWidth: 1, borderColor: colors.line }} />
              <T fig style={{ fontSize: 9, color: colors.muted }}>{k}</T>
            </View>
          ))}
        </View>
      </Card>
      <Card style={{ gap: 8 }}>
        <T style={{ fontFamily: fonts.textBold, fontSize: 18 }}>Hind Siliguri · বাংলা</T>
        <T fig style={{ fontFamily: fonts.figXBold, fontSize: 28 }}>৳1,80,000</T>
        <View style={{ flexDirection: 'row', gap: 6 }}>
          <Pill tone="good">{t('safe')}</Pill>
          <Pill tone="warn">{t('review')}</Pill>
          <Pill tone="bad">{t('unsafe')}</Pill>
          <Pill tone="neutral">{t('sandboxBadge')}</Pill>
        </View>
        <Button label={t('messagePreview')} onPress={() => setPreview(true)} />
        <SmsBubble label={t('smsPreview')} body={t('customerGetsSms')} />
      </Card>
      <Sheet title={t('messagePreview')} closeLabel={t('gotIt')} open={preview} onClose={() => setPreview(false)}>
        <SmsBubble label={t('sandboxBadge')} body={t('mockReply')} />
      </Sheet>
    </Screen>
  );
}
