import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { Banner, Button, Card, Field, QueryBoundary, T } from '@/components/ui';
import { fonts } from '@/constants/theme';
import { emailVerificationKey, recoveryApi } from '@/lib/api/recovery';
import { useRecoveryAction } from '@/lib/auth/recovery';
import { useSession } from '@/lib/auth/session';
import { usePrefs } from '@/lib/i18n';

export function AccountEmailSettings() {
  const { t, lang } = usePrefs();
  const { signOut } = useSession();
  const status = useQuery({
    queryKey: emailVerificationKey,
    queryFn: ({ signal }) => recoveryApi.status(signal),
  });
  const [password, setPassword] = useState('');
  const [sent, setSent] = useState(false);
  const action = useRecoveryAction();

  async function submit() {
    if (!password) return;
    if (await action.run((key) => recoveryApi.requestVerification(password, lang, key))) {
      setPassword('');
      setSent(true);
    }
  }

  return (
    <Card style={{ gap: 10 }}>
      <T style={{ fontFamily: fonts.textBold, fontSize: 16 }}>{t('accountEmail')}</T>
      <QueryBoundary q={status}>
        {({ verified }) => verified ? <Banner tone="good">{t('emailVerified')}</Banner> : (
          <>
            <T>{t('verifyEmailHelp')}</T>
            <Field label={t('password')} value={password} secureTextEntry autoComplete="current-password"
              autoCapitalize="none" autoCorrect={false} editable={!action.busy}
              onChangeText={(value) => { setPassword(value); action.edit(); setSent(false); }}
              onSubmitEditing={() => void submit()} />
            {sent ? <Banner tone="good">{t('verificationSent')}</Banner> : null}
            {action.error ? <Banner tone="bad">{t(action.error)}</Banner> : null}
            {action.error === 'verificationReauth' ? (
              <Button variant="outline" label={t('recoverBackToSignIn')} onPress={() => void signOut()} />
            ) : null}
            <Button label={t('verifySendLink')} busy={action.busy} disabled={!password}
              onPress={() => void submit()} />
          </>
        )}
      </QueryBoundary>
    </Card>
  );
}
