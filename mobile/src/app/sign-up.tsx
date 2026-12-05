import { SectorPicker } from '@/components/BusinessSector';
import { defaultSector } from '@/lib/sectors';
import { useRouter } from 'expo-router';
import { useRef, useState } from 'react';
import { Pressable, type TextInputInstance, View } from 'react-native';

import { AdvancePolicyPicker, usePolicyForm } from '@/components/AdvancePolicyPicker';
import { CashSettingsFields, useCashSettingsForm } from '@/components/CashSettingsFields';
import { Icon } from '@/components/Icon';
import { Banner, Button, Card, Field, Pill, Screen, T } from '@/components/ui';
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
  const [sector,setSector] = useState(defaultSector);
  const [business, setBusiness] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<StringKey | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const businessInput = useRef<TextInputInstance>(null);
  const emailInput = useRef<TextInputInstance>(null);
  const passwordInput = useRef<TextInputInstance>(null);
  const cash = useCashSettingsForm();
  const policy = usePolicyForm({ kind: 'unspecified' });
  const policyAvailable = isFeatureAvailable('advancePolicy', config.dataMode);
  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());
  const settingsValid = (!policyAvailable || !!policy.policy) && cash.valid;

  async function submit() {
    if (busy) return;
    setAttempted(true);
    if (!business.trim()) return businessInput.current?.focus();
    if (!emailValid) return emailInput.current?.focus();
    if (password.length < 12) return passwordInput.current?.focus();
    if (!settingsValid) {
      setExpanded(true);
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await signUp({
        email: email.trim(),
        password,
        business_name: business.trim(),
        sector,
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
        {config.dataMode === 'mock' ? <Pill tone="neutral">{t('demoData')}</Pill> : null}
        <Card style={{ gap: 12 }}>
          <Field ref={businessInput} label={t('businessName')} value={business} onChangeText={setBusiness}
            error={attempted && !business.trim() ? t('invalidBusinessName') : undefined}
            returnKeyType="next" submitBehavior="submit" onSubmitEditing={() => emailInput.current?.focus()} />
          <SectorPicker value={sector} onChange={setSector} />
          <Field ref={emailInput} label={t('email')} value={email} onChangeText={setEmail} autoCapitalize="none" autoCorrect={false}
            error={attempted && !emailValid ? t('enterEmail') : undefined}
            keyboardType="email-address" autoComplete="email" returnKeyType="next" submitBehavior="submit" onSubmitEditing={() => passwordInput.current?.focus()} />
          <Field ref={passwordInput} label={t('newPassword')} value={password} onChangeText={setPassword} secureTextEntry autoComplete="new-password"
            error={attempted && password.length < 12 ? t('passwordLengthHint') : undefined} autoCapitalize="none" autoCorrect={false} />
        </Card>
        <Pressable accessibilityRole="button" aria-expanded={expanded} accessibilityState={{ expanded }} onPress={() => setExpanded(!expanded)}
          style={{ minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 4 }}>
          <T style={{ flex: 1, fontFamily: fonts.textSemi, color: colors.accentInk }}>{t('optionalBusinessSetup')}</T>
          <View style={{ transform: [{ rotate: expanded ? '-90deg' : '90deg' }] }}><Icon name="chevron" color={colors.accentInk} size={18} /></View>
        </Pressable>
        {expanded && <>
          <Card style={{ gap: 8 }}>
            <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('policyTitle')}</T>
            <T style={{ color: colors.muted, fontSize: 12 }}>{t('policySub')}</T>
            {policyAvailable ? <AdvancePolicyPicker form={policy} allowLater /> : <Banner tone="soft">{t('policyUnavailable')}</Banner>}
          </Card>
          <Banner tone="soft">{t('cashSettingsOptional')}</Banner>
          <CashSettingsFields form={cash} editable={!busy} />
        </>}
        {error ? <Banner tone="bad">{t(error)}</Banner> : null}
        <Button label={t('signUp')} busy={busy} onPress={() => void submit()} />
      </>}
    </Screen>
  );
}
