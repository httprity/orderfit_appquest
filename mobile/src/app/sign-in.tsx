import { useRouter } from 'expo-router';
import { LinearGradient } from 'expo-linear-gradient';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon } from '@/components/Icon';
import { Banner, Button, Eyebrow, Field } from '@/components/ui';
import { fonts, shadow } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

export default function SignIn() {
  const { colors, t, lang, setLang } = usePrefs();
  const router = useRouter();
  const { signIn } = useSession();
  const insets = useSafeAreaInsets();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (busy || !email.trim() || !password) return;
    setBusy(true);
    setError(null);
    try {
      await signIn(email.trim(), password);
    } catch (e) {
      if (e instanceof ApiError) {
        setError(e.status === 401 ? t('wrongCredentials') : e.message);
      } else {
        setError(t('errorNetwork'));
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <LinearGradient
      colors={[colors.signInFrom, colors.paper]}
      locations={[0, 0.47]}
      start={{ x: 0.65, y: 0 }}
      end={{ x: 0.35, y: 1 }}
      style={[styles.fill, { paddingTop: insets.top }]}
    >
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.fill}>
        <ScrollView contentContainerStyle={[styles.content, { paddingBottom: 20 + insets.bottom }]} keyboardShouldPersistTaps="handled">
          <View style={styles.language}>
            {(['bn', 'en'] as const).map((choice) => {
              const selected = lang === choice;
              return (
                <Pressable
                  key={choice}
                  accessibilityRole="button"
                  accessibilityState={{ selected }}
                  onPress={() => setLang(choice)}
                  style={[
                    styles.languageButton,
                    choice === 'bn' ? styles.languageStart : styles.languageEnd,
                    { backgroundColor: selected ? colors.teal : colors.surface, borderColor: selected ? colors.teal : colors.line },
                  ]}
                >
                  <Text style={{ color: selected ? colors.onTeal : colors.muted, fontFamily: fonts.text, fontSize: 14 }}>
                    {choice === 'bn' ? 'বাংলা' : 'English'}
                  </Text>
                </Pressable>
              );
            })}
          </View>
          <View style={styles.hero}>
            <View style={[styles.logo, { backgroundColor: colors.brandFill }, shadow.signInLogo]}>
              <Icon name="signal" size={28} color="#fff" />
            </View>
            <Text style={[styles.wordmark, { color: colors.tealDark }]}>OrderFit</Text>
            <Text style={[styles.tagline, { color: colors.muted }]}>{t('signInHeroA')}{'\n'}{t('signInHeroB')}</Text>
          </View>
          <View style={[styles.card, { backgroundColor: colors.surface }, shadow.signInCard]}>
            <Eyebrow>{t('signInTag')}</Eyebrow>
            <Text accessibilityRole="header" style={[styles.title, { color: colors.ink }]}>{t('signInTitle')}</Text>
            <Text style={[styles.description, { color: colors.muted }]}>{t('signInSub')}</Text>
            <View style={styles.form}>
              <Field label={t('email')} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
              <Field label={t('password')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" onSubmitEditing={() => void submit()} />
              {error ? <Banner tone="bad">{error}</Banner> : null}
              <Button label={t('signInCta')} trailingIcon="chevron" onPress={() => void submit()} busy={busy} disabled={!email.trim() || !password} />
            </View>
            <View style={styles.secureNote}>
              <Icon name="shield" size={16} color={colors.muted} />
              <Text style={{ color: colors.muted, fontFamily: fonts.text, fontSize: 12 }}>{t('secure')}</Text>
            </View>
          </View>
          <View style={{ marginTop: 12 }}>
            <Button variant="outline" label={t('signUp')} onPress={() => router.push('/sign-up')} />
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  content: { padding: 20, width: '100%', maxWidth: 440, alignSelf: 'center' },
  language: { flexDirection: 'row', justifyContent: 'flex-end', paddingVertical: 7, marginVertical: -7 },
  languageButton: { minWidth: 64, minHeight: 48, paddingHorizontal: 8, borderWidth: 1, alignItems: 'center', justifyContent: 'center' },
  languageStart: { borderTopLeftRadius: 17, borderBottomLeftRadius: 17, borderRightWidth: 0 },
  languageEnd: { borderTopRightRadius: 17, borderBottomRightRadius: 17 },
  hero: { alignItems: 'center', paddingTop: 48, paddingBottom: 32 },
  logo: { width: 58, height: 58, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  wordmark: { fontFamily: fonts.figXBold, fontSize: 27, marginTop: 11 },
  tagline: { fontFamily: fonts.text, fontSize: 16, lineHeight: 23, textAlign: 'center' },
  card: { borderRadius: 20, padding: 22 },
  title: { fontFamily: fonts.textBold, fontSize: 22, lineHeight: 28, marginTop: 6, marginBottom: 4 },
  description: { fontFamily: fonts.text, fontSize: 14, marginBottom: 18 },
  form: { gap: 12 },
  secureNote: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, marginTop: 12 },
});
