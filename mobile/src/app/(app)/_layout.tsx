import { ConsultationProvider } from '@/lib/consultations';
import { useSession } from '@/lib/auth/session';
import { Stack } from 'expo-router';
import { Platform } from 'react-native';

import { MainNavigation } from '@/components/MainNavigation';
import { usePrefs } from '@/lib/i18n';
import { useReducedMotion } from '@/lib/use-reduced-motion';

export default function AppLayout() {
  const { colors } = usePrefs();
  const reduceMotion = useReducedMotion();
  const {state} = useSession();
  return (
    <ConsultationProvider key={state.status === "signed-in" ? state.userId + ":" + state.businessId : state.status}>
      <Stack
        screenOptions={{
          headerShown: false,
          contentStyle: { backgroundColor: colors.paper },
          animation: reduceMotion ? 'none' : Platform.OS === 'android' ? 'fade_from_bottom' : 'default',
        }}
      />
      <MainNavigation />
    </ConsultationProvider>
  );
}
