import { get, mutate } from '@/lib/api/client';
import type { Lang } from '@/lib/i18n';

const verificationPath = '/auth/email-verification';
const resetPath = '/auth/password-reset';
export const emailVerificationKey = ['account-email-verification'] as const;

export const recoveryApi = {
  status: (signal: AbortSignal) => get<{ verified: boolean }>(verificationPath, signal),
  requestVerification: (password: string, lang: Lang, idempotencyKey: string) =>
    mutate(verificationPath + '/request', 'POST', { password, lang }, { idempotencyKey }),
  confirmVerification: (token: string, idempotencyKey: string) =>
    mutate<void>(verificationPath + '/confirm', 'POST', { token }, { idempotencyKey }),
  requestReset: (email: string, lang: Lang, idempotencyKey: string) =>
    mutate(resetPath + '/request', 'POST', { email, lang }, { idempotencyKey }),
  confirmReset: (token: string, password: string, confirmation: string, idempotencyKey: string) =>
    mutate<void>(resetPath + '/confirm', 'POST', {
      token, password, password_confirmation: confirmation,
    }, { idempotencyKey }),
};
