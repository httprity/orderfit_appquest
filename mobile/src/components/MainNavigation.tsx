import { usePathname, useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon, type IconName } from '@/components/Icon';
import { fonts } from '@/constants/theme';
import { usePrefs, type StringKey } from '@/lib/i18n';

const TABS: readonly { href: '/' | '/orders' | '/cash' | '/more' | '/ask'; label: StringKey; icon: IconName }[] = [
  { href: '/', label: 'overview', icon: 'home' },
  { href: '/orders', label: 'orders', icon: 'order' },
  { href: '/ask', label: 'askTab', icon: 'message' },
  { href: '/cash', label: 'cash', icon: 'cash' },
  { href: '/more', label: 'more', icon: 'store' },
];

export function MainNavigation() {
  const path = usePathname();
  const router = useRouter();
  const { colors, scheme, t } = usePrefs();
  const insets = useSafeAreaInsets();
  const inBusiness = path === '/plan' || path.startsWith('/more/');
  const destination = inBusiness ? '/more' : path;
  const selected = TABS.findIndex((tab) => tab.href === destination);
  if (selected < 0) return null;

  return (
    <View pointerEvents="box-none" style={{ backgroundColor: colors.nav, borderTopColor: colors.lineSoft, borderTopWidth: StyleSheet.hairlineWidth, paddingBottom: Math.max(insets.bottom, 4) }}>
      <View nativeID={`orderfit-navigation-${scheme}`} accessibilityRole="tablist"
        style={{ alignSelf: 'center', width: '100%', maxWidth: 540 }}>
        <View style={{ flexDirection: 'row' }}>
          {TABS.map((tab) => {
            const on = tab.href === destination;
            return (
              <Pressable key={tab.href} accessibilityRole="tab" aria-selected={on} accessibilityState={{ selected: on }} onPress={() => {
                if (inBusiness) router.dismissTo(tab.href);
                else if (!on) router.navigate(tab.href);
              }} style={({ pressed }) => ({ flex: 1, minHeight: 54, alignItems: 'center', justifyContent: 'center', gap: 2, opacity: pressed ? 0.6 : 1 })}>
                <View style={{ paddingHorizontal: 10, paddingVertical: 3, borderRadius: 16, backgroundColor: on ? colors.accentSoft : 'transparent' }}>
                  <Icon name={tab.icon} size={23} stroke={on ? 2.4 : 1.7} color={on ? colors.accentInk : colors.navInactive} />
                </View>
                <Text style={{ fontSize: 12, color: on ? colors.accentInk : colors.navInactive, fontFamily: on ? fonts.textBold : fonts.textSemi }}>{t(tab.label)}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>
    </View>
  );
}
