import { useRouter } from 'expo-router';
import { useState } from 'react';

import { View } from 'react-native';

import { Banner, Button, Card, Field, Heading, IconTile, Screen } from '@/components/ui';
import { ApiError } from '@/lib/api/client';
import { config } from '@/lib/config';
import { useSession } from '@/lib/auth/session';
import { usePrefs, type StringKey } from '@/lib/i18n';

export default function SignUp() {
  const { t } = usePrefs();
  const { signUp } = useSession();
  const router = useRouter();
  const [name, setName] = useState('');
  const [business, setBusiness] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);
  const valid = name.trim() && business.trim() && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) && password.length >= 12;

  async function submit() {
    if (!valid || busy) return;
    setError(null);
    setBusy(true);
    try {
      await signUp({ email: email.trim(), password, full_name: name.trim(), business_name: business.trim(), currency: 'BDT', timezone: 'Asia/Dhaka' });
      setPassword('');
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 409 ? 'emailInUse' : 'errorGeneric');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen title={t('signUp')} back>
      {config.dataMode !== 'mock' ? <Banner tone="warn">{t('signupUnavailable')}</Banner> : saved ? <>
        <Banner tone="good">{t('signupSaved')}</Banner>
        <Button label={t('signInCta')} onPress={() => router.replace('/sign-in')} />
      </> : <>
        <View style={{ gap: 8, alignItems: 'center' }}>
          <IconTile name="store" size={56} />
          <Heading title={t('signUp')} subtitle={t('demoData')} centered />
        </View>
        <Card style={{ gap: 12 }}>
          <Field label={t('fullName')} value={name} onChangeText={setName} />
          <Field label={t('businessName')} value={business} onChangeText={setBusiness} />
          <Field label={t('email')} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
          <Field label={t('newPassword')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
        </Card>
        {error ? <Banner tone="bad">{t(error)}</Banner> : null}
        <Button label={t('signUp')} busy={busy} disabled={!valid} onPress={() => void submit()} />
      </>}
    </Screen>
  );
}
