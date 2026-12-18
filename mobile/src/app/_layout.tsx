import '../interaction.css';
import { HindSiliguri_400Regular } from '@expo-google-fonts/hind-siliguri/400Regular';
import { HindSiliguri_500Medium } from '@expo-google-fonts/hind-siliguri/500Medium';
import { HindSiliguri_600SemiBold } from '@expo-google-fonts/hind-siliguri/600SemiBold';
import { HindSiliguri_700Bold } from '@expo-google-fonts/hind-siliguri/700Bold';
import { Inter_500Medium } from '@expo-google-fonts/inter/500Medium';
import { Inter_600SemiBold } from '@expo-google-fonts/inter/600SemiBold';
import { Inter_700Bold } from '@expo-google-fonts/inter/700Bold';
import { Inter_800ExtraBold } from '@expo-google-fonts/inter/800ExtraBold';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ActivityIndicator, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { SessionProvider, useSession } from '@/lib/auth/session';
import { ApiError, NetworkError } from '@/lib/api/client';
import { PrefsProvider, usePrefs } from '@/lib/i18n';
import { useReducedMotion } from '@/lib/use-reduced-motion';

void SplashScreen.preventAutoHideAsync();

function Guarded() {
  const { state } = useSession();
  const { colors, scheme } = usePrefs();
  const reduceMotion = useReducedMotion();
  const [client] = useState(() => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: {
        staleTime: 15_000,
        retry: (failures, error) => failures === 0 &&
          (error instanceof NetworkError || (error instanceof ApiError && [502, 503, 504].includes(error.status))),
        retryDelay: () => 500 + Math.floor(Math.random() * 500),
      } },
    });
    queryClient.setQueryDefaults(['order-draft-attempt'], { gcTime: Infinity });
    queryClient.setQueryDefaults(['customer-create-attempt'], { gcTime: Infinity });
    return queryClient;
  });
  const signedOut = state.status === 'signed-out';
  const needsBusiness = state.status === 'select-business';
  const signedIn = state.status === 'signed-in';
  const cacheScope = state.status === 'signed-in' ? JSON.stringify([state.userId, state.businessId]) : null;
  const prevScopeRef = useRef<string | null>(null);

  // Authenticated caches must not survive logout, a user change or a business change. The cache is cleared
  // when a signed-in scope ends or is replaced, never when the first one starts: a restored session's screens
  // begin fetching in the same commit, and clearing then destroyed their in-flight queries (cold start and
  // reload stuck on "Loading…"). The cache is empty at start-up, and every scope exit clears it, so a new
  // scope never sees another's data. A layout effect clears before screens subscribe and fetch.
  useLayoutEffect(() => {
    if (prevScopeRef.current !== null && prevScopeRef.current !== cacheScope) client.clear();
    prevScopeRef.current = cacheScope;
  }, [cacheScope, client]);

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
        <Stack.Screen name="auth/forgot-password" />
        <Stack.Screen name="auth/reset-password" />
        <Stack.Screen name="auth/verify-email" />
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
