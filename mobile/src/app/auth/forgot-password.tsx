import { useRouter } from 'expo-router';
import { useState } from 'react';

import { Banner, Button, Card, Field, Screen } from '@/components/ui';
import { recoveryApi } from '@/lib/api/recovery';
import { useRecoveryAction } from '@/lib/auth/recovery';
import { usePrefs } from '@/lib/i18n';

export default function ForgotPassword() {
  const { lang, t } = usePrefs();
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [invalid, setInvalid] = useState(false);
  const action = useRecoveryAction();

  async function submit() {
    const address = email.trim();
    if (!/^[^@\s]+@[^@\s]+$/.test(address)) {
      setInvalid(true);
      return;
    }
    if (await action.run((key) => recoveryApi.requestReset(address, lang, key))) setSent(true);
  }

  return (
    <Screen title={t('resetPassword')} back={() => router.replace('/sign-in')}>
      <Card style={{ gap: 12 }}>
        {sent ? <Banner tone="good">{t('resetRequested')}</Banner> : (
          <>
            <Field label={t('email')} value={email} autoCapitalize="none" autoCorrect={false}
              keyboardType="email-address" autoComplete="email" maxLength={254}
              editable={!action.busy} error={invalid ? t('enterEmail') : undefined}
              onChangeText={(input) => { setEmail(input); setInvalid(false); action.edit(); }}
              onSubmitEditing={() => void submit()} />
            {action.error ? <Banner tone="bad">{t(action.error)}</Banner> : null}
            <Button label={t('resetSendLink')} busy={action.busy} onPress={() => void submit()} />
          </>
        )}
        <Button variant="outline" label={t('recoverBackToSignIn')} onPress={() => router.replace('/sign-in')} />
      </Card>
    </Screen>
  );
}
