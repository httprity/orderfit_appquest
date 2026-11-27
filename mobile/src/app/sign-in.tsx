import { useRouter } from 'expo-router';
import { Image } from 'expo-image';
import { LinearGradient } from 'expo-linear-gradient';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon } from '@/components/Icon';
import { OrderFitLogo } from '@/components/OrderFitLogo';
import { Banner, Button, Field } from '@/components/ui';
import { fonts, radius, shadow } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

export default function SignIn() {
  const { colors, t, lang, setLang } = usePrefs();
  const wide = useWindowDimensions().width >= 840;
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
    <View style={[styles.fill, { backgroundColor: colors.paper, paddingTop: insets.top }]}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={styles.fill}>
        <ScrollView contentContainerStyle={[styles.content, { paddingBottom: 24 + insets.bottom }]} keyboardShouldPersistTaps="handled">
          <View style={[styles.header, { borderBottomColor: colors.line }]}>
            <OrderFitLogo />
            <View style={[styles.language, { backgroundColor: colors.surface, borderColor: colors.line }]}>
              {(['bn', 'en'] as const).map((choice) => (
                <Pressable key={choice} accessibilityRole="button" accessibilityState={{ selected: lang === choice }}
                  onPress={() => setLang(choice)} style={[styles.languageButton, lang === choice && { backgroundColor: colors.accentSoft }]}>
                  <Text style={{ color: lang === choice ? colors.accentInk : colors.muted, fontFamily: fonts.textSemi, fontSize: 14 }}>
                    {choice === 'bn' ? 'বাংলা' : 'English'}
                  </Text>
                </Pressable>
              ))}
            </View>
          </View>
          <View style={[styles.panels, wide && styles.panelsWide]}>
            <View style={[styles.cover, { backgroundColor: colors.heroTo }, wide && styles.coverWide]}>
              <Image source={require('../../assets/images/trading-workshop.jpg')} style={StyleSheet.absoluteFill} contentFit="cover" accessible={false} />
              <LinearGradient colors={['transparent', 'rgba(26,16,10,0.63)', 'rgba(26,16,10,0.97)']} locations={[0, 0.36, 1]} style={StyleSheet.absoluteFill} />
              <Text style={[styles.coverTitle, wide && styles.coverTitleWide]}>
                {t('signInHeroA')} {t('signInHeroB')}
              </Text>
            </View>
            <View style={[styles.card, { backgroundColor: colors.surface, borderColor: colors.line }, shadow.signInCard, wide && styles.cardWide]}>
              <View style={[styles.keyTile, { backgroundColor: colors.accentSoft }]}>
                <Icon name="lock" color={colors.accentInk} size={21} />
              </View>
              <Text accessibilityRole="header" style={[styles.title, { color: colors.ink }]}>{t('signInTitle')}</Text>
              <Text style={[styles.description, { color: colors.muted }]}>{t('signInSub')}</Text>
              <View style={styles.form}>
                <Field label={t('email')} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
                <Field label={t('password')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" onSubmitEditing={() => void submit()} />
                {error ? <Banner tone="bad">{error}</Banner> : null}
                <Button label={t('signInCta')} trailingIcon="chevron" onPress={() => void submit()} busy={busy} disabled={!email.trim() || !password} />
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
  languageButton: { minHeight: 44, minWidth: 48, paddingHorizontal: 9, alignItems: 'center', justifyContent: 'center', borderRadius: 22 },
  panels: { width: '100%', maxWidth: 580, alignSelf: 'center', paddingTop: 16, gap: 16 },
  panelsWide: { flexDirection: 'row', maxWidth: '100%', paddingTop: 40, gap: 24 },
  cover: { minHeight: 174, borderRadius: radius.cardLg, overflow: 'hidden', justifyContent: 'flex-end', padding: 20 },
  coverWide: { flex: 1.12, padding: 32, minHeight: 430 },
  coverTitle: { color: 'white', fontFamily: fonts.textBold, fontSize: 25, lineHeight: 32, maxWidth: 440 },
  coverTitleWide: { fontSize: 37, lineHeight: 45 },
  card: { borderRadius: radius.cardLg, borderWidth: 1, padding: 20 },
  cardWide: { flex: 1, padding: 32, justifyContent: 'center' },
  keyTile: { width: 38, height: 38, borderRadius: 12, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  title: { fontFamily: fonts.textBold, fontSize: 25, lineHeight: 32 },
  description: { fontFamily: fonts.text, fontSize: 15, lineHeight: 22, marginTop: 4, marginBottom: 16 },
  form: { gap: 12 },
  register: { borderTopWidth: 1, paddingTop: 14, marginTop: 16 },
});
