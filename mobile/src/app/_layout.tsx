import '../interaction.css';
import {
  HindSiliguri_400Regular,
  HindSiliguri_500Medium,
  HindSiliguri_600SemiBold,
  HindSiliguri_700Bold,
} from '@expo-google-fonts/hind-siliguri';
import { Inter_500Medium, Inter_600SemiBold, Inter_700Bold, Inter_800ExtraBold } from '@expo-google-fonts/inter';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { SessionProvider, useSession } from '@/lib/auth/session';
import { PrefsProvider, usePrefs } from '@/lib/i18n';
import { useReducedMotion } from '@/lib/use-reduced-motion';

void SplashScreen.preventAutoHideAsync();

function Guarded() {
  const { state } = useSession();
  const { colors, scheme } = usePrefs();
  const reduceMotion = useReducedMotion();
  const [client] = useState(() => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 15000 } } });
    queryClient.setQueryDefaults(['order-draft-attempt'], { gcTime: Infinity });
    queryClient.setQueryDefaults(['customer-create-attempt'], { gcTime: Infinity });
    return queryClient;
  });
  const signedOut = state.status === 'signed-out';
  const needsBusiness = state.status === 'select-business';
  const signedIn = state.status === 'signed-in';
  const activeBusinessId = state.status === 'signed-in' ? state.businessId : null;
  const prevBusinessRef = useRef<string | null>(null);

  // Authenticated caches must not survive logout or a business change.
  useEffect(() => {
    if (prevBusinessRef.current !== activeBusinessId) {
      client.clear();
      prevBusinessRef.current = activeBusinessId;
    }
  }, [activeBusinessId, client]);

  if (state.status === 'loading') {
    return (
      <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.paper }}>
        <ActivityIndicator color={colors.accent} />
      </View>
    );
  }
  return (
    <QueryClientProvider client={client}>
      <StatusBar style={scheme === 'dark' ? 'light' : 'dark'} />
      <Stack
        screenOptions={{
          headerShown: false,
          contentStyle: { backgroundColor: colors.paper },
          animation: reduceMotion ? 'none' : 'fade',
          animationDuration: 200,
        }}
      >
        <Stack.Protected guard={signedOut}>
          <Stack.Screen name="sign-in" />
          <Stack.Screen name="sign-up" />
        </Stack.Protected>
        <Stack.Protected guard={needsBusiness}>
          <Stack.Screen name="select-business" />
        </Stack.Protected>
        <Stack.Protected guard={signedIn}>
          <Stack.Screen name="(app)" />
        </Stack.Protected>
      </Stack>
    </QueryClientProvider>
  );
}

export default function RootLayout() {
  const [loaded, error] = useFonts({
    HindSiliguri_400Regular,
    HindSiliguri_500Medium,
    HindSiliguri_600SemiBold,
    HindSiliguri_700Bold,
    Inter_500Medium,
    Inter_600SemiBold,
    Inter_700Bold,
    Inter_800ExtraBold,
  });
  useEffect(() => {
    if (loaded || error) void SplashScreen.hideAsync();
  }, [loaded, error]);
  if (!loaded && !error) return null;
  return (
    <SafeAreaProvider>
      <PrefsProvider>
        <SessionProvider>
          <Guarded />
        </SessionProvider>
      </PrefsProvider>
    </SafeAreaProvider>
  );
}
