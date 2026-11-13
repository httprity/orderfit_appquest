import { useState } from 'react';
import { Pressable, StyleSheet, TextInput } from 'react-native';

import { PlaceholderScreen } from '@/components/placeholder-screen';
import { ThemedText } from '@/components/themed-text';
import { Spacing } from '@/constants/theme';
import { useTheme } from '@/hooks/use-theme';
import { useSession } from '@/lib/auth/session';

/**
 * Minimal working sign-in so the navigation guard can be exercised. In mock mode any input
 * signs in. Real design, validation and error states: task FE-02.
 */
export default function SignIn() {
  const { signIn } = useSession();
  const theme = useTheme();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const input = [styles.input, { color: theme.text, backgroundColor: theme.backgroundElement }];

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await signIn(email.trim(), password);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Sign-in failed.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <PlaceholderScreen
      title="OrderFit"
      purpose="Sign in with your OrderFit account. Your Banglalink number is linked later, from the Plan screen."
      tasks={['FE-02', 'BE-01']}
      endpoints={['POST /api/v1/auth/mobile/signin (proposed)']}>
      <TextInput style={input} placeholder="Email" autoCapitalize="none" keyboardType="email-address"
        autoComplete="email" value={email} onChangeText={setEmail} />
      <TextInput style={input} placeholder="Password" secureTextEntry autoComplete="password"
        value={password} onChangeText={setPassword} />
      {error ? <ThemedText style={styles.error}>{error}</ThemedText> : null}
      <Pressable accessibilityRole="button" disabled={busy} onPress={submit}
        style={[styles.button, { backgroundColor: theme.text, opacity: busy ? 0.6 : 1 }]}>
        <ThemedText style={{ color: theme.background }} type="smallBold">
          {busy ? 'Signing in…' : 'Sign in'}
        </ThemedText>
      </Pressable>
    </PlaceholderScreen>
  );
}

const styles = StyleSheet.create({
  input: { borderRadius: 12, paddingHorizontal: Spacing.three, paddingVertical: Spacing.two, fontSize: 16 },
  button: { borderRadius: 12, alignItems: 'center', paddingVertical: Spacing.three },
  error: { color: '#C62828' },
});
