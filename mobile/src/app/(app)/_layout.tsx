import { Stack } from 'expo-router';

import { usePrefs } from '@/lib/i18n';

export default function AppLayout() {
  const { colors } = usePrefs();
  return <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.paper } }} />;
}
