import { usePathname, useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon, type IconName } from '@/components/Icon';
import { TabGlass } from '@/components/TabGlass';
import { fonts, shadow } from '@/constants/theme';
import { usePrefs, type StringKey } from '@/lib/i18n';

const TABS: readonly { href: '/' | '/orders' | '/cash' | '/more'; label: StringKey; icon: IconName }[] = [
  { href: '/', label: 'overview', icon: 'home' },
  { href: '/orders', label: 'orders', icon: 'order' },
  { href: '/cash', label: 'cash', icon: 'cash' },
  { href: '/more', label: 'more', icon: 'store' },
];

export function MainNavigation() {
  const path = usePathname();
  const router = useRouter();
  const { colors, scheme, t } = usePrefs();
  const insets = useSafeAreaInsets();
  const [trackWidth, setTrackWidth] = useState(0);
  const inBusiness = path === '/plan' || path.startsWith('/more/');
  const destination = inBusiness ? '/more' : path;
  const selected = TABS.findIndex((tab) => tab.href === destination);
  if (selected < 0) return null;

  return (
    <View pointerEvents="box-none" style={{ alignItems: 'center', marginTop: -8, paddingHorizontal: 12, paddingBottom: Math.max(insets.bottom, 8) }}>
      <View nativeID={`orderfit-navigation-${scheme}`} accessibilityRole="tablist" style={[{
        alignSelf: 'center', width: '100%', maxWidth: 540,
        padding: 4, borderRadius: 34, borderWidth: 1, borderColor: colors.line, backgroundColor: colors.nav,
      }, shadow.segment]}>
        <View onLayout={(event) => setTrackWidth(event.nativeEvent.layout.width)} style={{ flexDirection: 'row' }}>
          {trackWidth > 2 * TABS.length && <TabGlass index={selected} slotWidth={trackWidth / TABS.length} />}
          {TABS.map((tab) => {
            const on = tab.href === destination;
            return (
              <Pressable key={tab.href} accessibilityRole="tab" aria-selected={on} accessibilityState={{ selected: on }} onPress={() => {
                if (inBusiness) router.dismissTo(tab.href);
                else if (!on) router.navigate(tab.href);
              }} style={{ flex: 1, minHeight: 52, borderRadius: 28, alignItems: 'center', justifyContent: 'center', gap: 3 }}>
                <Icon name={tab.icon} size={21} color={on ? colors.accentInk : colors.navInactive} />
                <Text style={{ fontSize: 12, color: on ? colors.accentInk : colors.navInactive, fontFamily: on ? fonts.textBold : fonts.textSemi }}>{t(tab.label)}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>
    </View>
  );
}
