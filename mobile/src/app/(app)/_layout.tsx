import { ConsultationProvider } from '@/lib/consultations';
import { useSession } from '@/lib/auth/session';
import { Stack } from 'expo-router';

import { MainNavigation } from '@/components/MainNavigation';
import { usePrefs } from '@/lib/i18n';

export default function AppLayout() {
  const { colors } = usePrefs();
  const {state} = useSession();
  return (
    <ConsultationProvider key={state.status === "signed-in" ? state.userId + ":" + state.businessId : state.status}>
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.paper } }} />
      <MainNavigation />
    </ConsultationProvider>
  );
}
