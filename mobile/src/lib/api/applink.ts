/**
 * App-facing Applink endpoints on the OrderFit backend (NOT Applink itself: the app never
 * calls Applink and never sees credentials, referenceNo, requestCorrelator or subscriberId).
 *
 * FINALIZED SD-02 CONTRACT (with SD-01 pricing/purpose codes explicitly gated as "TBD" until
 * confirmed), owned by System Design + Backend (tasks SD-02, BE-05..BE-07).
 * - Signup writes require the selected business's owner and an `Idempotency-Key` UUID.
 * - Reads use OrderFit's local PostgreSQL mirror (`subscription` / `charges/{id}`).
 * - Keep this file and `docs/appquest/APPLINK-INTEGRATION.md` in sync.
 */
import { get, mutate, type WriteOptions } from '@/lib/api/client';

export type SubscriptionState =
  | 'NOT_LINKED'
  | 'INITIAL'
  | 'REG_PENDING'
  | 'REGISTERED'
  | 'TRIAL'
  | 'TEMPORARY_BLOCKED'
  | 'UNREGISTERED'
  | 'CANCEL_PENDING';

export type Plan = { readonly name: string; readonly amount_bdt: string; readonly frequency: string };
export type SubscriptionView = {
  readonly state: SubscriptionState;
  /** Masked for display, e.g. "88019•••••376". */
  readonly msisdn_display: string | null;
  readonly plan: Plan;
  readonly confirmed_at: string | null;
  readonly cancel_available: boolean;
  readonly signup_available: boolean;
  readonly signup_terms: { readonly version: string; readonly consent_text: string; readonly plan: Plan } | null;
  readonly otp_attempt: OtpAttempt | null;
};

/** The backend keeps the Applink referenceNo server-side and returns only an opaque attempt id. */
export type OtpAttempt = {
  readonly attempt_id: string;
  readonly expires_at: string;
  readonly status: 'REQUESTING' | 'READY';
};

export type ChargeState = 'PENDING_OTP' | 'SUBMITTED' | 'PAID' | 'FAILED' | 'UNKNOWN';
export type ChargeView = {
  readonly charge_id: string;
  readonly state: ChargeState;
  readonly amount_bdt: string;
  readonly purpose: string;
};

export const applinkApi = {
  subscription: (businessId: string, signal?: AbortSignal) =>
    get<SubscriptionView>('/applink/subscription', signal, { 'X-Business-Id': businessId }),

  /** Consent: the screen must show plan, amount (BDT) and frequency before calling this. */
  requestSubscriptionOtp: (businessId: string, msisdn: string, termsVersion: string, key: string) =>
    mutate<OtpAttempt>('/applink/subscription/otp', 'POST', { msisdn, terms_version: termsVersion }, {
      idempotencyKey: key, headers: { 'X-Business-Id': businessId },
    }),
  verifySubscriptionOtp: (businessId: string, attemptId: string, otp: string, key: string) =>
    mutate<SubscriptionView>('/applink/subscription/otp/verify', 'POST', { attempt_id: attemptId, otp }, {
      idempotencyKey: key, headers: { 'X-Business-Id': businessId },
    }),
  unsubscribe: (businessId: string, key: string) =>
    mutate<SubscriptionView>('/applink/subscription/cancel', 'POST', {}, {
      idempotencyKey: key, headers: { 'X-Business-Id': businessId },
    }),

  /** CaaS step 1. Nothing is charged until the user enters the OTP and step 2 succeeds. */
  startCharge: (purpose: string, opts?: WriteOptions) =>
    mutate<ChargeView>('/applink/charges', 'POST', { purpose }, opts),
  confirmCharge: (chargeId: string, otp: string, opts?: WriteOptions) =>
    mutate<ChargeView>(`/applink/charges/${chargeId}/otp`, 'POST', { otp }, opts),
  charge: (chargeId: string) => get<ChargeView>(`/applink/charges/${chargeId}`),
};
