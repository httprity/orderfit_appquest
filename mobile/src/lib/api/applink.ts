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
import { get, getPdf, mutate } from '@/lib/api/client';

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
  readonly sms_available: boolean;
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

export type ReportQuote = {
  readonly amount_bdt: string;
  readonly currency: 'BDT';
  readonly msisdn_display: string;
  readonly consent_version: string;
};
export type ReportPurchase = { readonly charge: ChargeView | null; readonly quote: ReportQuote | null };
export type ReportPurchaseSummary = ChargeView & { readonly evaluation_id: string; readonly evaluated_at: string };

/** Carrier acceptance only. delivery_confirmed stays false until a delivery report arrives. */
export type SmsAlertResult = {
  readonly sent: boolean;
  readonly accepted: boolean;
  readonly delivery_confirmed: boolean;
  readonly request_id: string | null;
  readonly masked_address: string;
};

const scope = (businessId: string) => ({ 'X-Business-Id': businessId });
const reportPath = (evaluationId: string) => '/applink/reports/' + encodeURIComponent(evaluationId);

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
  /**
   * Read an existing carrier subscription. OrderFit attaches it only after this owner
   * has already proved control of the number with a handset PIN.
   */
  verifyExistingSubscription: (businessId: string, msisdn: string, key: string) =>
    mutate<SubscriptionView>('/applink/subscription/verify', 'POST', { msisdn }, {
      idempotencyKey: key, headers: { 'X-Business-Id': businessId },
    }),
  unsubscribe: (businessId: string, key: string) =>
    mutate<SubscriptionView>('/applink/subscription/cancel', 'POST', {}, {
      idempotencyKey: key, headers: { 'X-Business-Id': businessId },
    }),

  /** One SMS to the business's own subscribed number. Owner or risk officer only. */
  sendSmsAlert: (businessId: string, message: string, key: string) =>
    mutate<SmsAlertResult>('/applink/alerts/sms', 'POST', { message }, {
      idempotencyKey: key, headers: scope(businessId),
    }),

  reports: (businessId: string, signal?: AbortSignal) =>
    get<ReportPurchaseSummary[]>('/applink/reports', signal, scope(businessId)),
  report: (businessId: string, evaluationId: string, signal?: AbortSignal) =>
    get<ReportPurchase>(reportPath(evaluationId), signal, scope(businessId)),
  reportPdf: (businessId: string, evaluationId: string) =>
    getPdf(reportPath(evaluationId) + '/pdf', scope(businessId)),
  startCharge: (businessId: string, evaluationId: string, quote: ReportQuote, key: string) =>
    mutate<ChargeView>('/applink/charges', 'POST', {
      purpose: 'decision_report_export', evaluation_id: evaluationId, consent_version: quote.consent_version,
    }, { headers: scope(businessId), idempotencyKey: key }),
  confirmCharge: (businessId: string, chargeId: string, otp: string, key: string) =>
    mutate<ChargeView>('/applink/charges/' + encodeURIComponent(chargeId) + '/otp', 'POST', { otp },
      { headers: scope(businessId), idempotencyKey: key }),
};
