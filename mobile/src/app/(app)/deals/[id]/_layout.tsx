import { Stack, useLocalSearchParams } from 'expo-router';
import { Platform } from 'react-native';

import { DecisionProvider } from '@/components/decision/DecisionState';
import { useSession } from '@/lib/auth/session';
import { useReducedMotion } from '@/lib/use-reduced-motion';

export default function OrderLayout() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { state } = useSession();
  const reduceMotion = useReducedMotion();
  const scope = state.status === 'signed-in' ? JSON.stringify([state.userId, state.businessId, id]) : state.status;
  return (
    <DecisionProvider key={scope}>
      <Stack screenOptions={{ headerShown: false, animation: reduceMotion || Platform.OS === 'web' ? 'none' : 'default' }} />
    </DecisionProvider>
  );
}
