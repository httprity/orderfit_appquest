import { Redirect } from 'expo-router';
import { isFeatureAvailable } from '@/lib/api/availability';
import { config } from '@/lib/config';
import { useState } from 'react';
import { View } from 'react-native';

import { Banner, Button, Card, Heading, Pill, Screen, Sheet, SmsBubble, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { usePrefs } from '@/lib/i18n';

/** Not backed in production builds: redirect instead of showing simulated content. */
export default function DesignSystemRoute() {
  if (!isFeatureAvailable('designShowcase', config.dataMode)) return <Redirect href="/" />;
  return <DesignSystem />;
}

function DesignSystem() {
  const { colors, t } = usePrefs();
  const [preview, setPreview] = useState(false);
  const swatches = ['accent', 'paper', 'ink', 'greenSoft', 'amberSoft', 'redSoft'] as const;
  return (
    <Screen title={t('designSystem')} back>
      <Card style={{ gap: 12 }}>
        <Heading title={t('colorPalette')} />
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {swatches.map((k) => (
            <View key={k} style={{ width: '30.8%', flexGrow: 1, gap: 4 }}>
              <View style={{ height: 68, borderRadius: 12, backgroundColor: colors[k], borderWidth: 1, borderColor: colors.line }} />
              <T fig style={{ fontSize: 11, color: colors.muted }}>{colors[k].toUpperCase()}</T>
            </View>
          ))}
        </View>
      </Card>
      <Card style={{ gap: 8 }}>
        <Heading title={t('typography')} />
        <T style={{ fontFamily: fonts.textBold, fontSize: 18 }}>Hind Siliguri · বাংলা</T>
        <T fig style={{ fontFamily: fonts.figXBold, fontSize: 28 }}>৳1,80,000</T>
      </Card>
      <Card style={{ gap: 10 }}>
        <Heading title={t('statusLabels')} />
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
          <Pill tone="good">{t('safe')}</Pill>
          <Pill tone="warn">{t('review')}</Pill>
          <Pill tone="bad">{t('unsafe')}</Pill>
          <Pill tone="neutral">{t('sandboxBadge')}</Pill>
        </View>
      </Card>
      <Card style={{ gap: 10 }}>
        <Heading title={t('messagePreview')} />
        <Button label={t('messagePreview')} onPress={() => setPreview(true)} />
        <SmsBubble label={t('smsPreview')} body={t('customerGetsSms')} />
        <Banner tone="soft">{t('sandboxNote')}</Banner>
      </Card>
      <Sheet title={t('messagePreview')} icon="message" closeLabel={t('gotIt')} open={preview} onClose={() => setPreview(false)}>
        <SmsBubble label={t('sandboxBadge')} body={t('mockReply')} />
      </Sheet>
    </Screen>
  );
}
