/**
 * App-facing Applink endpoints on the OrderFit backend (NOT Applink itself: the app never
 * calls Applink and never sees credentials, referenceNo, requestCorrelator or subscriberId).
 *
 * FINALIZED SD-02 CONTRACT (with SD-01 pricing/purpose codes explicitly gated as "TBD" until
 * confirmed), owned by System Design + Backend (tasks SD-02, BE-05..BE-07).
 * - Writes require `owner` or `risk_officer` role and an `Idempotency-Key` UUID.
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
  | 'UNREGISTERED';

export type SubscriptionView = {
  readonly state: SubscriptionState;
  /** Masked for display, e.g. "88019•••••376". */
  readonly msisdn_display: string | null;
  readonly plan: { readonly name: string; readonly amount_bdt: string; readonly frequency: string };
  readonly confirmed_at: string | null;
};

/** The backend keeps the Applink referenceNo server-side and returns only an opaque attempt id. */
export type OtpAttempt = { readonly attempt_id: string; readonly expires_at: string };

export type ChargeState = 'PENDING_OTP' | 'SUBMITTED' | 'PAID' | 'FAILED' | 'UNKNOWN';
export type ChargeView = {
  readonly charge_id: string;
  readonly state: ChargeState;
  readonly amount_bdt: string;
  readonly purpose: string;
};

export const applinkApi = {
  subscription: () => get<SubscriptionView>('/applink/subscription'),

  /** Consent: the screen must show plan, amount (BDT) and frequency before calling this. */
  requestSubscriptionOtp: (msisdn: string, consentText: string, opts?: WriteOptions) =>
    mutate<OtpAttempt>('/applink/subscription/otp', 'POST', { msisdn, consent_text: consentText }, opts),
  verifySubscriptionOtp: (attemptId: string, otp: string, opts?: WriteOptions) =>
    mutate<SubscriptionView>('/applink/subscription/otp/verify', 'POST', { attempt_id: attemptId, otp }, opts),
  unsubscribe: (opts?: WriteOptions) => mutate<SubscriptionView>('/applink/subscription/cancel', 'POST', {}, opts),

  /** CaaS step 1. Nothing is charged until the user enters the OTP and step 2 succeeds. */
  startCharge: (purpose: string, opts?: WriteOptions) =>
    mutate<ChargeView>('/applink/charges', 'POST', { purpose }, opts),
  confirmCharge: (chargeId: string, otp: string, opts?: WriteOptions) =>
    mutate<ChargeView>(`/applink/charges/${chargeId}/otp`, 'POST', { otp }, opts),
  charge: (chargeId: string) => get<ChargeView>(`/applink/charges/${chargeId}`),
};
