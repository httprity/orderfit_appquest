import { useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'expo-router';
import { useState } from 'react';

import { Banner, Button, Card, Field, Screen, T } from '@/components/ui';
import { emailVerificationKey, recoveryApi } from '@/lib/api/recovery';
import { useEmailLinkToken, useRecoveryAction } from '@/lib/auth/recovery';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

export default function VerifyEmail() {
  const { t } = usePrefs();
  const { state, signIn } = useSession();
  const router = useRouter();
  const client = useQueryClient();
  const token = useEmailLinkToken();
  const action = useRecoveryAction('verificationLinkInvalid');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [done, setDone] = useState(false);
  const signedOut = state.status === 'signed-out';
  const finish = () => router.replace(signedOut ? '/sign-in' : state.status === 'select-business' ? '/select-business' : '/more/settings');

  async function submitSignIn() {
    if (!email.trim() || !password) return;
    if (await action.run(() => signIn(email.trim(), password))) setPassword('');
  }

  async function confirm() {
    if (!token) return;
    if (await action.run((key) => recoveryApi.confirmVerification(token, key))) {
      setDone(true);
      void client.invalidateQueries({ queryKey: emailVerificationKey });
    }
  }

  return (
    <Screen title={t('verifyEmail')} back={finish}>
      <Card style={{ gap: 12 }}>
        {done ? <Banner tone="good">{t('emailVerified')}</Banner> : !token ? (
          <Banner tone="bad">{t('verificationLinkInvalid')}</Banner>
        ) : signedOut ? (
          <>
            <T>{t('verificationSignIn')}</T>
            <Field label={t('email')} value={email} autoCapitalize="none" autoCorrect={false}
              autoComplete="email" keyboardType="email-address" editable={!action.busy}
              onChangeText={(input) => { setEmail(input); action.edit(); }} />
            <Field label={t('password')} value={password} secureTextEntry autoComplete="current-password"
              autoCapitalize="none" autoCorrect={false} editable={!action.busy}
              onChangeText={(input) => { setPassword(input); action.edit(); }}
              onSubmitEditing={() => void submitSignIn()} />
            <Button label={t('signInCta')} busy={action.busy} disabled={!email.trim() || !password}
              onPress={() => void submitSignIn()} />
          </>
        ) : (
          <>
            <T>{t('verificationConfirmHint')}</T>
            <Button label={t('verifyEmail')} busy={action.busy} onPress={() => void confirm()} />
          </>
        )}
        {action.error ? <Banner tone="bad">{t(action.error)}</Banner> : null}
        <Button variant="outline" label={t(signedOut ? 'recoverBackToSignIn' : 'settings')} onPress={finish} />
      </Card>
    </Screen>
  );
}
