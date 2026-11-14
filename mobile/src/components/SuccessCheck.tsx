import { useEffect, useState } from 'react';
import { AccessibilityInfo, Animated, Platform } from 'react-native';

import { Icon } from '@/components/Icon';
import { usePrefs } from '@/lib/i18n';

export function SuccessCheck() {
  const { colors } = usePrefs();
  const [scale] = useState(() => new Animated.Value(1));

  useEffect(() => {
    let active = true;
    const animation = Animated.spring(scale, { toValue: 1, friction: 6, useNativeDriver: Platform.OS !== 'web' });
    void AccessibilityInfo.isReduceMotionEnabled().then((reduce) => {
      if (active && !reduce) {
        scale.setValue(0.72);
        animation.start();
      }
    }).catch(() => undefined);
    return () => { active = false; animation.stop(); };
  }, [scale]);

  return (
    <Animated.View accessibilityElementsHidden importantForAccessibility="no-hide-descendants"
      style={{ width: 56, height: 56, borderRadius: 28, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.greenSoft, transform: [{ scale }] }}>
      <Icon name="check" color={colors.green} size={28} />
    </Animated.View>
  );
}
