import { LinearGradient } from 'expo-linear-gradient';
import { useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Icon } from '@/components/Icon';
import { Banner, Button, Field } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { ApiError } from '@/lib/api/client';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

export default function SignIn() {
  const { colors, t, lang, setLang, scheme } = usePrefs();
  const { signIn } = useSession();
  const insets = useSafeAreaInsets();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await signIn(email.trim(), password);
    } catch (e) {
      setError(e instanceof ApiError && e.status === 401 ? t('wrongCredentials') : t('errorNetwork'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <LinearGradient colors={scheme === 'dark' ? [colors.paper, colors.paper] : ['#eff8f5', colors.paper]} start={{ x: 0.3, y: 0 }} end={{ x: 0.7, y: 1 }} style={{ flex: 1, paddingTop: insets.top }}>
      <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={{ padding: 22, gap: 18, flexGrow: 1, justifyContent: 'center' }} keyboardShouldPersistTaps="handled">
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <View style={{ width: 58, height: 58, borderRadius: 18, backgroundColor: colors.teal, alignItems: 'center', justifyContent: 'center' }}>
                <Text style={{ color: colors.onTeal, fontFamily: fonts.figXBold, fontSize: 30 }}>৳</Text>
              </View>
              <Text style={{ color: colors.tealDark, fontFamily: fonts.figXBold, fontSize: 27 }}>OrderFit</Text>
            </View>
            <View style={{ flexDirection: 'row', backgroundColor: colors.tabsBg, borderRadius: 999, padding: 3 }}>
              {(['bn', 'en'] as const).map((l) => (
                <Pressable key={l} accessibilityRole="button" accessibilityState={{ selected: lang === l }} onPress={() => setLang(l)} style={{ paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: lang === l ? colors.surface : 'transparent' }}>
                  <Text style={{ color: lang === l ? colors.tealDark : colors.muted, fontFamily: fonts.textBold, fontSize: 12 }}>{l === 'bn' ? 'বাংলা' : 'EN'}</Text>
                </Pressable>
              ))}
            </View>
          </View>
          <View>
            <Text style={{ color: colors.ink, fontFamily: fonts.textBold, fontSize: 26, lineHeight: 36 }}>{t('signInHeroA')}</Text>
            <Text style={{ color: colors.teal, fontFamily: fonts.textBold, fontSize: 26, lineHeight: 36 }}>{t('signInHeroB')}</Text>
          </View>
          <View style={{ backgroundColor: colors.surface, borderRadius: 20, padding: 22, gap: 12, borderWidth: 1, borderColor: colors.line }}>
            <Text style={{ color: colors.teal, fontFamily: fonts.textBold, fontSize: 11, letterSpacing: 1 }}>{t('signInTag')}</Text>
            <Text style={{ color: colors.ink, fontFamily: fonts.textBold, fontSize: 20 }}>{t('signInTitle')}</Text>
            <Text style={{ color: colors.muted, fontFamily: fonts.text, fontSize: 14 }}>{t('signInSub')}</Text>
            <Field label={t('email')} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
            <Field label={t('password')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" onSubmitEditing={() => void submit()} />
            {error ? <Banner tone="bad">{error}</Banner> : null}
            <Button label={t('signInCta')} onPress={() => void submit()} busy={busy} disabled={!email || !password} />
          </View>
          <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6 }}>
            <Icon name="lock" size={14} color={colors.muted} />
            <Text style={{ color: colors.muted, fontFamily: fonts.text, fontSize: 12 }}>{t('secure')}</Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </LinearGradient>
  );
}
