import { useRouter } from 'expo-router';
import { useState } from 'react';

import { Banner, Button, Card, Field, Screen, T } from '@/components/ui';
import { recoveryApi } from '@/lib/api/recovery';
import { useEmailLinkToken, useRecoveryAction } from '@/lib/auth/recovery';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

export default function ResetPassword() {
  const { t } = usePrefs();
  const router = useRouter();
  const { state, signOut } = useSession();
  const token = useEmailLinkToken();
  const action = useRecoveryAction('resetLinkInvalid');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [attempted, setAttempted] = useState(false);
  const [done, setDone] = useState(false);
  const valid = Array.from(password).length >= 15;
  const matches = password === confirmation;

  async function submit() {
    setAttempted(true);
    if (!token || !valid || !matches) return;
    if (await action.run((key) => recoveryApi.confirmReset(token, password, confirmation, key))) {
      setDone(true);
      setPassword('');
      setConfirmation('');
    }
  }

  async function finish() {
    if (state.status !== 'signed-out') await signOut();
    router.replace('/sign-in');
  }

  return (
    <Screen title={t('resetPassword')} back={() => void finish()}>
      <Card style={{ gap: 12 }}>
        {done ? <Banner tone="good">{t('resetComplete')}</Banner> : token ? (
          <>
            <T>{t('resetPasswordHint')}</T>
            <Field label={t('resetNewPassword')} value={password} secureTextEntry autoComplete="new-password"
              autoCapitalize="none" autoCorrect={false} maxLength={256} editable={!action.busy}
              error={attempted && !valid ? t('resetPasswordHint') : undefined}
              onChangeText={(value) => { setPassword(value); action.edit(); }} />
            <Field label={t('confirmNewPassword')} value={confirmation} secureTextEntry autoComplete="new-password"
              autoCapitalize="none" autoCorrect={false} maxLength={256} editable={!action.busy}
              error={attempted && !matches ? t('resetPasswordsMismatch') : undefined}
              onChangeText={(value) => { setConfirmation(value); action.edit(); }}
              onSubmitEditing={() => void submit()} />
            {action.error ? <Banner tone="bad">{t(action.error)}</Banner> : null}
            <Button label={t('resetPassword')} busy={action.busy} onPress={() => void submit()} />
          </>
        ) : <Banner tone="bad">{t('resetLinkInvalid')}</Banner>}
        {!done && (!token || action.error === 'resetLinkInvalid') ? (
          <Button variant="outline" label={t('resetSendLink')} onPress={() => router.replace('/auth/forgot-password')} />
        ) : null}
        <Button variant="outline" label={t('recoverBackToSignIn')} onPress={() => void finish()} />
      </Card>
    </Screen>
  );
}
