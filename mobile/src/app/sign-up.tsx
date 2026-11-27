import { useRouter } from 'expo-router';
import { useState } from 'react';

import { View } from 'react-native';

import { AdvancePolicyPicker, usePolicyForm } from '@/components/AdvancePolicyPicker';
import { CashSettingsFields, useCashSettingsForm } from '@/components/CashSettingsFields';
import { Banner, Button, Card, Field, Heading, IconTile, Screen, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { isFeatureAvailable } from '@/lib/api/availability';
import { ApiError } from '@/lib/api/client';
import { saveSignupPolicy } from '@/lib/api/hooks';
import { config } from '@/lib/config';
import { useSession } from '@/lib/auth/session';
import { usePrefs, type StringKey } from '@/lib/i18n';

export default function SignUp() {
  const { t, colors } = usePrefs();
  const { signUp } = useSession();
  const router = useRouter();
  const [business, setBusiness] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);
  const cash = useCashSettingsForm();
  const policy = usePolicyForm({ kind: 'unspecified' });
  const policyAvailable = isFeatureAvailable('advancePolicy', config.dataMode);
  const valid = business.trim() && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) && password.length >= 12 && (!policyAvailable || !!policy.policy) && cash.valid;

  async function submit() {
    if (!valid || busy) return;
    setError(null);
    setBusy(true);
    try {
      await signUp({
        email: email.trim(),
        password,
        business_name: business.trim(),
        currency: 'BDT',
        timezone: 'Asia/Dhaka',
        cash_settings: cash.value,
      });
      if (policyAvailable && policy.policy) await saveSignupPolicy(email, policy.policy);
      setPassword('');
      setSaved(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setError('emailInUse');
      else if (err instanceof ApiError && err.status === 429) setError('signupRateLimited');
      else if (err instanceof ApiError && err.status === 422) setError('invalidBusinessName');
      else setError('errorGeneric');
    } finally {
      setBusy(false);
    }
  }

  return (
    <Screen title={t('signUp')} back>
      {saved ? <>
        <Banner tone="good">{t('signupSaved')}</Banner>
        <Button label={t('signInCta')} onPress={() => router.replace('/sign-in')} />
      </> : <>
        <View style={{ gap: 8, alignItems: 'center' }}>
          <IconTile name="store" size={56} />
          <Heading title={t('signUp')} subtitle={config.dataMode === 'mock' ? t('demoData') : undefined} centered />
        </View>
        <Card style={{ gap: 12 }}>
          <Field label={t('businessName')} value={business} onChangeText={setBusiness} />
          <Field label={t('email')} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
          <Field label={t('newPassword')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password" />
        </Card>
        <Card style={{ gap: 8 }}>
          <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('policyTitle')}</T>
          <T style={{ color: colors.muted, fontSize: 12 }}>{t('policySub')}</T>
          {policyAvailable ? <AdvancePolicyPicker form={policy} allowLater /> : <Banner tone="soft">{t('policyUnavailable')}</Banner>}
        </Card>
        <Banner tone="soft">{t('cashSettingsOptional')}</Banner>
        <CashSettingsFields form={cash} editable={!busy} />
        {error ? <Banner tone="bad">{t(error)}</Banner> : null}
        <Button label={t('signUp')} busy={busy} disabled={!valid} onPress={() => void submit()} />
      </>}
    </Screen>
  );
}
