import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { DarkTheme, DefaultTheme, Stack, ThemeProvider } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { useEffect, useState } from 'react';
import { useColorScheme } from 'react-native';

import { SessionProvider, useSession } from '@/lib/auth/session';

SplashScreen.preventAutoHideAsync();

function RootNavigator() {
  const { state } = useSession();

  useEffect(() => {
    if (state.status !== 'loading') SplashScreen.hideAsync();
  }, [state.status]);

  if (state.status === 'loading') return null;
  const signedIn = state.status === 'signed-in';

  return (
    <Stack>
      <Stack.Protected guard={!signedIn}>
        <Stack.Screen name="sign-in" options={{ title: 'Sign in' }} />
      </Stack.Protected>
      <Stack.Protected guard={signedIn}>
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="deals/new" options={{ title: 'New order', presentation: 'modal' }} />
        <Stack.Screen name="deals/[id]/index" options={{ title: 'Order' }} />
        <Stack.Screen name="deals/[id]/negotiate" options={{ title: 'Negotiate' }} />
        <Stack.Screen name="plan/index" options={{ title: 'OrderFit plan' }} />
        <Stack.Screen name="plan/link-number" options={{ title: 'Link Banglalink number' }} />
        <Stack.Screen name="plan/pay" options={{ title: 'Pay with mobile balance' }} />
      </Stack.Protected>
    </Stack>
  );
}

export default function RootLayout() {
  const colorScheme = useColorScheme();
  const [queryClient] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: 1 } } }));

  return (
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <ThemeProvider value={colorScheme === 'dark' ? DarkTheme : DefaultTheme}>
          <RootNavigator />
        </ThemeProvider>
      </SessionProvider>
    </QueryClientProvider>
  );
}
