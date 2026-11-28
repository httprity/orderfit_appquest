import { Image } from 'expo-image';

import { usePrefs } from '@/lib/i18n';

const lightWordmark = require('../../assets/brand/orderfit-horizontal-orange.svg');
const darkWordmark = require('../../assets/brand/orderfit-horizontal-orange-reversed.svg');

export function OrderFitLogo() {
  const { scheme } = usePrefs();
  return (
    <Image
      accessible
      accessibilityLabel="OrderFit"
      source={scheme === 'dark' ? darkWordmark : lightWordmark}
      contentFit="contain"
      style={{ width: 154, height: 40, flexShrink: 1 }}
    />
  );
}
