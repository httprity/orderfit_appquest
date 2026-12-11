import { Tabs } from 'expo-router';

import { usePrefs } from '@/lib/i18n';
import { useReducedMotion } from '@/lib/use-reduced-motion';

export default function TabsLayout() {
  const { colors } = usePrefs();
  const reduceMotion = useReducedMotion();
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        sceneStyle: { backgroundColor: colors.paper },
        animation: reduceMotion ? 'none' : 'fade',
      }}
      tabBar={() => null}
    >
      <Tabs.Screen name="index" />
      <Tabs.Screen name="orders" />
      <Tabs.Screen name="ask" />
      <Tabs.Screen name="cash" />
      <Tabs.Screen name="more" />
    </Tabs>
  );
}
