import { Tabs } from 'expo-router';

import { usePrefs } from '@/lib/i18n';

export default function TabsLayout() {
  const { colors } = usePrefs();
  return (
    <Tabs screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: colors.paper } }} tabBar={() => null}>
      <Tabs.Screen name="index" />
      <Tabs.Screen name="orders" />
      <Tabs.Screen name="cash" />
      <Tabs.Screen name="more" />
    </Tabs>
  );
}
