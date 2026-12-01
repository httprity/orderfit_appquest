import { usePathname, useRouter } from 'expo-router';
import { Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon, type IconName } from '@/components/Icon';
import { fonts } from '@/constants/theme';
import { usePrefs, type StringKey } from '@/lib/i18n';
import { useTabKeyboard } from '@/lib/use-tab-keyboard';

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
  const keyboard = useTabKeyboard();
  const inBusiness = path === '/plan' || path.startsWith('/more/');
  const destination = inBusiness ? '/more' : path;
  const selected = TABS.findIndex((tab) => tab.href === destination);
  if (selected < 0) return null;

  return (
    <View pointerEvents="box-none" style={{ backgroundColor: colors.nav, borderTopColor: colors.lineSoft, borderTopWidth: 1, paddingBottom: Math.max(insets.bottom, 4) }}>
      <View {...keyboard.listProps} nativeID={`orderfit-navigation-${scheme}`} accessibilityRole="tablist"
        style={{ alignSelf: 'center', width: '100%', maxWidth: 540 }}>
        <View style={{ flexDirection: 'row' }}>
          {TABS.map((tab) => {
            const on = tab.href === destination;
            return (
              <Pressable key={tab.href} {...keyboard.itemProps(tab.href, on)} accessibilityRole="tab" aria-selected={on} accessibilityState={{ selected: on }} onPress={() => {
                if (inBusiness) router.dismissTo(tab.href);
                else if (!on) router.navigate(tab.href);
              }} style={{ flex: 1, minHeight: 52, borderRadius: 28, alignItems: 'center', justifyContent: 'center', gap: 3 }}>
                <View style={{ paddingHorizontal: 10, paddingVertical: 3, borderRadius: 16, backgroundColor: on ? colors.accentSoft : 'transparent' }}>
                  <Icon name={tab.icon} size={21} color={on ? colors.accentInk : colors.navInactive} />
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
