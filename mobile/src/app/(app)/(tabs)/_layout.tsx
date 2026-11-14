import { Tabs, useRouter } from 'expo-router';
import { Pressable, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon, type IconName } from '@/components/Icon';
import { fonts, layout } from '@/constants/theme';
import { usePrefs, type StringKey } from '@/lib/i18n';

const TABS: readonly { name: string; label: StringKey; icon: IconName }[] = [
  { name: 'index', label: 'overview', icon: 'home' },
  { name: 'orders', label: 'orders', icon: 'order' },
  { name: 'cash', label: 'cash', icon: 'cash' },
  { name: 'more', label: 'more', icon: 'more' },
];

function TabBar({ state }: { state: { index: number; routes: readonly { key: string; name: string }[] } }) {
  const router = useRouter();
  const navigation = { navigate: (n: string) => router.navigate((n === 'index' ? '/' : `/${n}`) as never) };
  const { colors, t } = usePrefs();
  const insets = useSafeAreaInsets();
  return (
    <View style={{ height: layout.bottomNav + insets.bottom, paddingBottom: insets.bottom, flexDirection: 'row', alignItems: 'center', gap: 6, paddingHorizontal: 8, backgroundColor: colors.nav, borderTopWidth: 1, borderTopColor: colors.line }}>
      {TABS.map((tab) => {
        const idx = state.routes.findIndex((r) => r.name === tab.name);
        const on = state.index === idx;
        return (
          <Pressable key={tab.name} accessibilityRole="tab" accessibilityState={{ selected: on }} onPress={() => navigation.navigate(tab.name)} style={{ flex: 1, height: 58, borderRadius: 14, alignItems: 'center', justifyContent: 'center', gap: 3, backgroundColor: on ? colors.tealSoft : 'transparent' }}>
            <Icon name={tab.icon} size={21} color={on ? colors.teal : colors.navInactive} />
            <Text style={{ fontSize: 12, color: on ? colors.teal : colors.navInactive, fontFamily: on ? fonts.textBold : fonts.textSemi }}>{t(tab.label)}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export default function TabsLayout() {
  return (
    <Tabs screenOptions={{ headerShown: false }} tabBar={(p) => <TabBar state={p.state} />}>
      <Tabs.Screen name="index" />
      <Tabs.Screen name="orders" />
      <Tabs.Screen name="cash" />
      <Tabs.Screen name="more" />
    </Tabs>
  );
}
