import { GlassView, isGlassEffectAPIAvailable, isLiquidGlassAvailable } from 'expo-glass-effect';
import { LinearGradient } from 'expo-linear-gradient';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { AccessibilityInfo, Animated, Platform, StyleSheet } from 'react-native';

import { usePrefs } from '@/lib/i18n';

const nativeGlass = Platform.OS === 'ios' && isGlassEffectAPIAvailable() && isLiquidGlassAvailable();
const nativeDriver = Platform.OS !== 'web';

export function TabGlass({ index, slotWidth }: { index: number; slotWidth: number }) {
  const { scheme } = usePrefs();
  const dark = scheme === 'dark';
  const [position] = useState(() => new Animated.Value(index));
  const [stretch] = useState(() => new Animated.Value(1));
  const [reduceMotion, setReduceMotion] = useState(true);
  const previous = useRef(index);

  useEffect(() => {
    let active = true;
    const subscription = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduceMotion);
    void AccessibilityInfo.isReduceMotionEnabled().then((value) => {
      if (active) setReduceMotion(value);
    }).catch(() => undefined);
    return () => { active = false; subscription?.remove(); };
  }, []);

  useLayoutEffect(() => {
    const changed = previous.current !== index;
    previous.current = index;
    if (reduceMotion || !changed) {
      position.setValue(index);
      stretch.setValue(1);
      return;
    }
    // Retarget the same lens from its current position, including during a second tap.
    const movement = Animated.parallel([
      Animated.spring(position, { toValue: index, stiffness: 335, damping: 32, mass: 0.82, useNativeDriver: nativeDriver }),
      Animated.sequence([
        Animated.timing(stretch, { toValue: 1.12, duration: 90, useNativeDriver: nativeDriver }),
        Animated.spring(stretch, { toValue: 1, stiffness: 310, damping: 23, mass: 0.7, useNativeDriver: nativeDriver }),
      ]),
    ]);
    movement.start();
    return () => movement.stop();
  }, [index, reduceMotion, position, stretch]);

  return (
    <Animated.View pointerEvents="none" aria-hidden accessible={false}
      style={[styles.lens, {
        width: slotWidth - 2,
        borderColor: dark ? 'rgba(255,215,179,0.26)' : 'rgba(182,112,59,0.26)',
        transform: [{ translateX: Animated.multiply(position, slotWidth) }, { scaleX: stretch }],
      }]}>
      {nativeGlass ? (
        <GlassView colorScheme={scheme} glassEffectStyle="regular" tintColor={dark ? '#764424' : '#ffe1c5'} style={StyleSheet.absoluteFill} />
      ) : (
        <LinearGradient colors={dark ? ['#665347', '#44352b', '#523928'] : ['#fffcf8', '#ffe9d7', '#ffdcc1']}
          locations={[0, 0.5, 1]} start={{ x: 0.2, y: 0 }} end={{ x: 0.75, y: 1 }} style={StyleSheet.absoluteFill} />
      )}
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  lens: {
    position: 'absolute', left: 1, top: 0, bottom: 0, borderRadius: 28, borderWidth: 1, overflow: 'hidden',
    boxShadow: '0 2px 4px rgba(70,40,20,0.12), inset 0 1px 1px rgba(255,255,255,0.45)',
  },
});
