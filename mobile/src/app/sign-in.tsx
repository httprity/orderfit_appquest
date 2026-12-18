import { useRouter } from 'expo-router';
import { LinearGradient } from 'expo-linear-gradient';
import { useRef, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, type TextInputInstance, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { OrderFitLogo } from '@/components/OrderFitLogo';
import { Banner, Button, Field } from '@/components/ui';
import { fonts, radius, shadow } from '@/constants/theme';
import { ApiError, NetworkError } from '@/lib/api/client';
import { useSession } from '@/lib/auth/session';
import { config } from '@/lib/config';
import { usePrefs, type StringKey } from '@/lib/i18n';

export default function SignIn() {
  const { colors, t, lang, setLang } = usePrefs();
  const { width, height, fontScale } = useWindowDimensions();
  const wide = width >= 840;
  const compact = !wide && (height < 740 || fontScale > 1.25);
  const emailInput = useRef<TextInputInstance>(null);
  const passwordInput = useRef<TextInputInstance>(null);
  const router = useRouter();
  const { signIn } = useSession();
  const insets = useSafeAreaInsets();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);

  const submit = async () => {
    if (busy) return;
    setError(null);
    setAttempted(true);
    if (!email.trim()) return emailInput.current?.focus();
    if (!password) return passwordInput.current?.focus();
    setBusy(true);
    try {
      await signIn(email.trim(), password);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setError('wrongCredentials');
      else if (e instanceof ApiError && e.status === 429) setError('signupRateLimited');
      else setError(e instanceof NetworkError ? 'errorNetwork' : 'errorGeneric');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={[styles.fill, { backgroundColor: colors.paper, paddingTop: insets.top }]}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.fill}>
        <ScrollView contentContainerStyle={[styles.content, { paddingBottom: 24 + insets.bottom }]} keyboardShouldPersistTaps="handled">
          <View style={[styles.header, { borderBottomColor: colors.line }]}>
            <OrderFitLogo />
            <View style={[styles.language, { backgroundColor: colors.surface, borderColor: colors.line }]}>
              {(['bn', 'en'] as const).map((choice) => (
                <Pressable key={choice} accessibilityRole="button" aria-pressed={lang === choice} accessibilityState={{ selected: lang === choice }}
                  onPress={() => setLang(choice)} style={[styles.languageButton, lang === choice && { backgroundColor: colors.accentSoft }]}>
                  <Text style={{ color: lang === choice ? colors.accentInk : colors.muted, fontFamily: fonts.textSemi, fontSize: 14 }}>
                    {choice === 'bn' ? 'বাংলা' : 'English'}
                  </Text>
                </Pressable>
              ))}
            </View>
          </View>
          <View style={[styles.panels, wide && styles.panelsWide]}>
            {(wide || height >= 560) && <View style={[styles.cover, { backgroundColor: colors.heroTo }, compact && styles.coverCompact, wide && styles.coverWide]}>
              <LinearGradient colors={[colors.statement, colors.heroFrom]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={StyleSheet.absoluteFill} />
              <View pointerEvents="none" style={styles.arc} />
              <Text style={[styles.coverTitle, wide && styles.coverTitleWide]}>
                {t('signInHeroA')} {t('signInHeroB')}
              </Text>
            </View>}
            <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.line }, shadow.signInCard, wide && styles.cardWide]}>
              <Text accessibilityRole="header" style={[styles.title, { color: colors.ink }]}>{t('signInTitle')}</Text>
              <View style={styles.form}>
                <Field ref={emailInput} label={t('email')} value={email} onChangeText={setEmail} autoCapitalize="none" autoCorrect={false} keyboardType="email-address" autoComplete="email"
                  error={attempted && !email.trim() ? t('enterEmail') : undefined}
                  returnKeyType="next" submitBehavior="submit" onSubmitEditing={() => passwordInput.current?.focus()} />
                <Field ref={passwordInput} label={t('password')} value={password} onChangeText={setPassword} secureTextEntry
                  error={attempted && !password ? t('enterPassword') : undefined}
                  autoCapitalize="none" autoCorrect={false} autoComplete="current-password" returnKeyType="go" onSubmitEditing={() => void submit()} />
                {error ? <Banner tone="bad">{t(error)}</Banner> : null}
                <Button label={t('signInCta')} trailingIcon="chevron" onPress={() => void submit()} busy={busy} />
                {config.dataMode === 'live' ? (
                  <Button variant="outline" label={t('forgotPassword')} onPress={() => router.push('/auth/forgot-password')} />
                ) : null}
              </View>
              <View style={[styles.register, { borderTopColor: colors.lineSoft }]}>
                <Button variant="outline" label={t('signUp')} onPress={() => router.push('/sign-up')} />
              </View>
            </View>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { width: '100%', maxWidth: 1080, alignSelf: 'center', paddingHorizontal: 16 },
  header: { minHeight: 80, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderBottomWidth: 1, gap: 12 },
  language: { flexDirection: 'row', borderRadius: 24, borderWidth: 1, padding: 2 },
  languageButton: { minHeight: 48, minWidth: 48, paddingHorizontal: 9, alignItems: 'center', justifyContent: 'center', borderRadius: 22 },
  panels: { width: '100%', maxWidth: 580, alignSelf: 'center', paddingTop: 16, gap: 16 },
  panelsWide: { flexDirection: 'row', maxWidth: '100%', paddingTop: 40, gap: 24 },
  cover: { minHeight: 174, borderRadius: radius.cardLg, overflow: 'hidden', justifyContent: 'flex-end', padding: 20 },
  arc: { position: 'absolute', right: -65, top: -130, width: 240, height: 240, borderRadius: 120, borderWidth: 30, borderColor: 'rgba(255,190,110,0.12)' },
  coverCompact: { minHeight: 96, padding: 14 },
  coverWide: { flex: 1.12, padding: 32, minHeight: 430 },
  coverTitle: { color: 'white', fontFamily: fonts.textBold, fontSize: 25, lineHeight: 32, maxWidth: 440 },
  coverTitleWide: { fontSize: 37, lineHeight: 45 },
  card: { borderRadius: radius.cardLg, borderWidth: 1, padding: 20 },
  cardWide: { flex: 1, padding: 32, justifyContent: 'center' },
  title: { fontFamily: fonts.textBold, fontSize: 25, lineHeight: 32 },
  form: { gap: 12, marginTop: 16 },
  register: { borderTopWidth: 1, paddingTop: 14, marginTop: 16 },
});
