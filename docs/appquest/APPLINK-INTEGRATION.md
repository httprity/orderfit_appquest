# Applink integration

Source of truth for API shapes: Applink's published docs (dev.applink.com.bd) and the official
Applink skill. This file records how OrderFit uses each API. Prices and final scope: **SD-01**.

## The mapping (proposal, keeps the product idea unchanged)

| API | OrderFit use | Channel | Tasks |
|---|---|---|---|
| **OTP** (`/otp/request`, `/otp/verify`) | Link the owner's Banglalink number to their OrderFit account. The PIN verifies the number. Subscriber-specific carrier confirmation activates the local plan | App → backend | BE-05, FE-09 |
| **Subscription** (`/subscription/send`, notifications) | "OrderFit Pro", a monthly BDT plan. Signup starts in the app with OTP. The local mirror controls Pro entitlement | App | BE-05, FE-09 |
| **CaaS** (`/caas/direct/debit` → `/caas/otp/verify`, charging notification) | One-off paid actions, for example a decision report export. Two steps, OTP-authorised per payment | App → backend | BE-06, FE-09 |
| **SMS** (`/sms/send`, MO, delivery reports) | Alerts to consented subscribers: reserve breach on a new order, approval needed, evaluation ready. MO keywords `STATUS`, `STOP`/`UNSUB` | Phone | BE-07 |
| **USSD** (`/ussd/send`, USSD callback) | Feature-phone menu: latest order verdict, today's cash headroom, subscribe/unsubscribe. View-only: approvals stay in the app behind password step-up | Any phone | BE-08 |

USSD menu draft (≤160 chars per screen, `0` always goes back or exits):

```
mo-init *CODE#   → mt-cont "OrderFit\n1. Latest order\n2. Cash today\n3. My plan\n0. Exit"
"1"              → mt-fin  "OF-1001: accept with changes. Open the app to review."
"2"              → mt-fin  "Cash today: BDT …, reserve OK."
"3"              → mt-cont "Plan: Pro (active)\n1. Unsubscribe\n0. Back"
```

## Architecture rules (non-negotiable)

1. **Only the backend talks to Applink.** Credentials (`applicationId`, `password`) live in
   backend env vars. The app never sees them, nor `referenceNo`, `requestCorrelator` or
   `subscriberId`.
2. **OTP is not authentication.** Users sign in with their OrderFit session. A fresh OTP is
   only for linking a number or a genuine re-verification event.
3. **Entitlement comes from our mirror.** A scheduled subscriber-specific lookup updates the mirror.
   An authenticated notification schedules an earlier lookup. Sign-in and page load read the mirror.
4. **CaaS is two-step.** `P1003` from step 1 means the OTP was sent and nothing was charged.
   Persist `externalTrxId` before sending; store `requestCorrelator`; step 2 sends it as
   `referenceNo`. Settle only from the charging notification. A timeout is UNKNOWN: never
   re-run step 1.
5. **Consent before register, disclosure before charge.** Record who, when, channel, wording
   shown and amount. Unsubscribe in every channel.
6. **Persist subscription notifications before ACK.** Authenticate the application ID and
   password, enforce the configured source IP allowlist, and discard the password before storage.
   Acknowledge duplicates without scheduling another lookup.
7. **Rate-limit** OTP requests (per number and per IP) and OTP verify attempts (per reference).
8. **Never log** `password`, OTPs, `referenceNo`, `requestCorrelator`.
9. Applink features are **outside** the financial engine and AI layer
   (the mobile architecture tests should enforce this boundary as the modules land).

## App-facing endpoints (finalized SD-02 contract; SD-01 prices gated)

Defined in [mobile/src/lib/api/applink.ts](../../mobile/src/lib/api/applink.ts) and called via `mobile/src/lib/api/client.ts` (which prefixes `/api/v1`).

### 1. Endpoint inventory, roles, and idempotency

| Method | Path | Allowed roles | `Idempotency-Key` | Notes |
|---|---|---|---|---|
| `GET` | `/api/v1/applink/subscription` | Any business member (`owner`, `risk_officer`, `commercial_lead`, `auditor`, `viewer`) | No | Reads OrderFit's local PostgreSQL mirror only; never calls Applink |
| `POST` | `/api/v1/applink/subscription/otp` | `owner` | **Required (UUID)** | Reserves the number, records consent and requests an OTP |
| `POST` | `/api/v1/applink/subscription/otp/verify` | `owner` | **Required (UUID)** | Verifies the carrier PIN (4–10 digits; live PINs are five) against `attempt_id`; returns the pending plan |
| `POST` | `/api/v1/applink/subscription/verify` | `owner` | **Required (UUID)** | Looks up one number with `getSubscriberChargingInfo`. Attaches `REGISTERED` or `TRIAL` only when this owner already has a handset-PIN record for that number. Does not send OTP, change price, or change frequency |
| `POST` | `/api/v1/applink/subscription/cancel` | `owner` | **Required (UUID)** | Records cancellation and returns the Plan snapshot at admission |
| `GET` | `/api/v1/applink/reports` | Any business member | No | Lists purchases by saved evaluation revision |
| `GET` | `/api/v1/applink/reports/{evaluation_id}` | Any business member | No | Reads charge state and an owner-only quote when available |
| `GET` | `/api/v1/applink/reports/{evaluation_id}/pdf` | Any business member | No | Downloads the paid revision after membership verification |
| `POST` | `/api/v1/applink/charges` | `owner` | **Required (UUID)** | CaaS step 1 (`/caas/direct/debit`); `amount_bdt` resolved server-side from `SD-01` catalogue; blocked while `TBD` |
| `POST` | `/api/v1/applink/charges/{charge_id}/otp` | `owner` | **Required (UUID)** | CaaS step 2 (`/caas/otp/verify`); transitions `PENDING_OTP` → `SUBMITTED` (or `UNKNOWN` on timeout) |
| `GET` | `/api/v1/applink/charges/{charge_id}` | Any business member | No | Reads persisted `ChargeView`; app polls while state is `PENDING_OTP`, `SUBMITTED`, or `UNKNOWN` |

All endpoints require a valid OrderFit `Authorization: Bearer <token>` session. Unauthorized roles receive `403 APPLINK_FORBIDDEN`. Missing or invalid Bearer tokens receive `401 UNAUTHENTICATED` / `401 SESSION_EXPIRED`.

### Cancellation and billing number replacement

- Plan shows cancellation when `cancel_available` is true for the owner. The owner sends an empty request to the cancel route with the selected business and a UUID
  key. A successful request returns the Plan snapshot at admission. Replaying the key returns
  that snapshot, including after a replacement. GET returns the current state. Already inactive
  plans are a no-op.
- `CANCEL_PENDING` suppresses alerts and keeps the old number reserved. Only an explicit
  unregister result for the requested subscriber or an exact subscriber match in a successful
  charging-info lookup confirms cancellation. A notification wakes reconciliation.
- The authenticated SMS callback accepts exact `STOP` or `UNSUB` commands (optionally prefixed
  with `ORDERFIT`). The callback and cancellation are saved together before acknowledgment.
  Unmatched sources have no carrier side effects. Confirmation texts are best effort and
  are sent only after durable confirmation.
- On `UNREGISTERED`, owners can link a replacement through the same consent and OTP flow.
  Pending cancellation blocks replacement signup.

- The worker records dispatch intent before contacting Applink. Connection refusal, DNS
  failure, and explicit application, network-allowlist, or provisioning rejections can retry.
  An ambiguous response or worker exit after claiming dispatch recovers through charging-info
  lookups. If the carrier still reports service active after an uncertain dispatch, support
  must resolve cancellation with the carrier. The number stays reserved until a lookup observes
  confirmed cancellation.

### 2. Consent text, `SD-01` pricing gate, and OTP expiry

- **Signup price and availability:** GET returns `signup_available` and optional `signup_terms`
  containing the exact BDT monthly price, consent text and version. Signup requires an approved
  positive monthly price, both OTP endpoints, subscriber charging info, the unregister endpoint,
  and server-side credentials.
  Set `APPLINK_OTP_REPLAY_KEY` to a stable server-side secret of at least 32 random bytes that
  differs from the carrier password. The developer mock uses loopback HTTP. Other signup
  and reconciliation endpoints require HTTPS.
  Tests use synthetic prices and a loopback mock.
- **Consent and selection:** The app sends the selected `X-Business-Id` and
  `{msisdn, terms_version}` after explicit acceptance. The API accepts `01XXXXXXXXX`,
  `8801XXXXXXXXX`, and `+8801XXXXXXXXX` as the same canonical number. Before requesting the OTP,
  it commits the actor, business, exact terms, version, timestamp, and one durable reservation.
  A stale version returns `409 APPLINK_TERMS_CHANGED`. Only the owner who requested a PIN
  receives the recoverable `otp_attempt` from GET. Other members see the masked plan summary.
- **CaaS disclosure (`POST /applink/charges`):**
  - Request passes `{ "purpose": "<purpose_code>" }`; the server resolves the exact BDT amount from the `SD-01` catalogue (never trusting a client-supplied amount) and rejects unknown or unpriced purposes (`422 INVALID_INPUT` or `409 APPLINK_PRICE_TBD`).
- **OTP expiry & rate limits:**
  - `POST /applink/subscription/otp` returns `{ "attempt_id": "<uuid>", "expires_at": "<ISO-8601 UTC>", "status": "READY" }` with a server-enforced TTL (default **300 seconds / 5 minutes**).
  - OTP requests are rate-limited per canonical number, IP, and actor. A one-minute number and business
    cooldown also applies. Both limits return a `429` with `Retry-After`. A send with an unknown
    outcome returns `REQUESTING` and retains the reservation through expiry.
  - Verification attempts are capped per `attempt_id` (default **5 attempts**). Expired attempts return `410 OTP_EXPIRED`; exhausted attempts return `409 OTP_ATTEMPTS_EXCEEDED`. After expiry or exhaustion, the user must request a fresh `attempt_id`.

### 3. Error envelope & idempotent request replay

- **Standard error envelope** (matches `backend/orderfit_mobile/errors.py` and `mobile/src/lib/api/client.ts`):
  ```json
  {
    "error": {
      "code": "APPLINK_PRICE_TBD",
      "message": "Subscription pricing is not yet confirmed."
    }
  }
  ```
- **Safe error codes** (credentials, `password`, `referenceNo`, `requestCorrelator`, `subscriberId`, and raw provider `E13xx` codes are never returned to the app):
  - `401 UNAUTHENTICATED` / `SESSION_EXPIRED`
  - `403 APPLINK_FORBIDDEN`
  - `404 OTP_ATTEMPT_NOT_FOUND`
  - `409 APPLINK_PRICE_TBD`, `APPLINK_TERMS_CHANGED`, `IDEMPOTENCY_CONFLICT`,
    `APPLINK_SIGNUP_PENDING`, `APPLINK_NUMBER_RESERVED`, `OTP_ATTEMPTS_EXCEEDED`, or
    `APPLINK_ALREADY_SUBSCRIBED` (AppLink `E1351`: the number is already registered, so no PIN was sent)
  - `410 OTP_EXPIRED`
  - `422 INVALID_INPUT`, `INVALID_OTP`, or `NUMBER_NOT_ELIGIBLE`
  - `429 APPLINK_OTP_RATE_LIMITED` or `APPLINK_OTP_COOLDOWN`
  - `503 APPLINK_UNAVAILABLE`
- **Idempotent replay:**
  - Every `POST` endpoint requires `Idempotency-Key: <UUID>` (`422 INVALID_INPUT` if missing).
  - For OTP signup and verification, replay uses the actor, business, route and key. An identical
    request recovers the stored result or the in-progress state without repeating the provider call.
  - Reusing the same `Idempotency-Key` with a different JSON body returns `409 IDEMPOTENCY_CONFLICT`.

### 4. Entitlement, settlement evidence, pending/unknown display, and reconciliation

- **Subscription entitlement:**
  - Entitlement comes strictly from OrderFit's PostgreSQL mirror (`GET /api/v1/applink/subscription`).
  - Pro features are unlocked **only** when `state` is `REGISTERED` or `TRIAL` (with `confirmed_at` set from provider evidence).
  - `INITIAL` covers OTP delivery and entry. `REG_PENDING` covers verification and carrier
    confirmation. A successful OTP response binds the opaque subscriber ID. A matching, successful
    charging-info entry then confirms `REGISTERED` or `TRIAL`.
  - An ambiguous verification retains the reservation until the carrier can establish the outcome.
    A lookup on its own cannot establish OTP verification for a pre-existing active subscriber.
  - `POST /api/v1/applink/subscription/verify` asks the carrier about one owner-supplied number.
    `REGISTERED` and `TRIAL` are written into the local mirror only when `applink_otp_attempt`
    already shows that this owner proved control of that billing address (`verified_at` or phase
    `SUBMITTED`). Otherwise the audit row is `UNPROVEN`, the business stays `NOT_LINKED`, and no
    price, frequency, OTP, or callback allow-list is changed. A timeout is `UNKNOWN`, never
    `UNREGISTERED`, and the same idempotency key does not call the carrier again.
  - `TEMPORARY_BLOCKED` displays a warning/blocked state and gates Pro features; `UNREGISTERED` clears entitlement and allows re-linking.
- **Charge settlement evidence & `UNKNOWN` handling:**
  - `ChargeState` transitions: `PENDING_OTP` (step 1 `P1003` — nothing charged) → `SUBMITTED` (step 2 OTP verified) → `PAID` | `FAILED`.
  - `PAID` is recorded **only** when `/applink/callbacks/caas/notification` (or reconciliation) confirms final settlement and matching `amount_bdt` for `externalTrxId`.
  - On step-1 or step-2 timeout/ambiguous network failure, the charge transitions to `UNKNOWN`. The UI displays a neutral/warning "Outcome unknown — checking with carrier. Do not retry payment" message and polls `GET /api/v1/applink/charges/{id}` until `/caas/notification` or reconciliation resolves it to `PAID` or `FAILED`. **Never** re-run step 1 for an `UNKNOWN` charge.
- **Callbacks & reconciliation:**
  - Planned mobile callback routes (reference stubs in `backend_legacy/orderfit/applink/callbacks.py`): `/applink/callbacks/sms/mo`, `/applink/callbacks/sms/delivery-report`, `/applink/callbacks/ussd`, `/applink/callbacks/subscription/notification`, `/applink/callbacks/caas/notification`.
  - All callbacks restrict access to Applink egress IPs, redact `password` before logging/storage, persist an idempotent job keyed by provider ID (`requestId` / `externalTrxId` / `sessionId + ussdOperation`), and immediately return HTTP `200 {"statusCode":"S1000","statusDetail":"Success"}`.
  - Subscription notifications schedule `getSubscriberChargingInfo`. The lookup applies only to
    the matching subscriber and current reconciliation claim. Delayed notifications cannot directly
    restore entitlement. `base_size` is a connectivity check.
  - SMS and USSD ingress require `APPLINK_ALLOWED_SOURCE_IPS`. Configure trusted proxy handling
    at the ingress so the API receives the carrier peer. Direct, client-authored SMS sends stay
    available only in the loopback mock until order-event alerts land in ticket 04.
- **Identity & sandbox authority separation:**
  - OrderFit sign-in (`POST /api/v1/auth/mobile/signin`) authenticates business membership; Applink OTP only links a Banglalink MSISDN for billing/alerts and never issues a session or grants business access.
  - Order confirmation, deterministic financial evaluation, password step-up approval, and `[SANDBOX]` execution remain completely independent of Applink.

### 5. Representative JSON examples

**`GET /api/v1/applink/subscription` (200 OK — `SD-01` price still `TBD`, not linked):**
```json
{
  "state": "NOT_LINKED",
  "msisdn_display": null,
  "plan": {
    "name": "OrderFit Pro",
    "amount_bdt": "TBD",
    "frequency": "monthly"
  },
  "confirmed_at": null,
  "signup_available": false,
  "signup_terms": null,
  "otp_attempt": null
}
```

**`POST /api/v1/applink/subscription/otp` (409 Conflict — gated while `SD-01` price is `TBD`):**
```json
{
  "error": {
    "code": "APPLINK_PRICE_TBD",
    "message": "Subscription pricing is not yet confirmed."
  }
}
```

**`POST /api/v1/applink/subscription/otp` (201 Created — after the owner accepts the current disclosed terms):**
```json
// Request (with Authorization: Bearer <token>, Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000)
{
  "msisdn": "01712345678",
  "terms_version": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
}

// Response
{
  "attempt_id": "8b7a9c10-3e4f-4a12-9c01-1234567890ab",
  "expires_at": "2026-12-01T10:05:00Z",
  "status": "READY"
}
```

**`POST /api/v1/applink/subscription/otp/verify` (200 OK — awaiting subscriber notification):**
```json
// Request (with Idempotency-Key: 6ba7b810-9dad-11d1-80b4-00c04fd430c8)
{
  "attempt_id": "8b7a9c10-3e4f-4a12-9c01-1234567890ab",
  "otp": "123456"
}

// Response
{
  "state": "REG_PENDING",
  "msisdn_display": "88017•••••678",
  "plan": {
    "name": "OrderFit Pro",
    "amount_bdt": "99.00",
    "frequency": "monthly"
  },
  "confirmed_at": null
}
```

**`GET /api/v1/applink/subscription` (200 OK — after `/subscription/notification` settles):**
```json
{
  "state": "REGISTERED",
  "msisdn_display": "88017•••••678",
  "plan": {
    "name": "OrderFit Pro",
    "amount_bdt": "99.00",
    "frequency": "monthly"
  },
  "confirmed_at": "2026-12-01T10:01:12Z"
}
```

**`POST /api/v1/applink/charges` (201 Created — CaaS step 1 `P1003`):**
```json
// Request (with Idempotency-Key: 7d444840-9dc0-11d1-b245-5ffdce74fad2)
{
  "purpose": "decision_report_export",
  "evaluation_id": "641bdff4-cdb1-43d4-b67f-9feaf287ebf6",
  "consent_version": "e53d8aa4ac3051a8804bc705a7445da976540641bca3b581a1b065e6738ec5f5"
}

// Response
{
  "charge_id": "chg_01JDR8X9K2M4N6P8Q0R2S4T6V8",
  "state": "PENDING_OTP",
  "amount_bdt": "25.00",
  "purpose": "decision_report_export"
}
```

**`POST /api/v1/applink/charges/{charge_id}/otp` (200 OK — step 2 submitted, or `UNKNOWN` on timeout):**
```json
// Request (with Idempotency-Key: 9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d)
{
  "otp": "654321"
}

// Response (normal step 2)
{
  "charge_id": "chg_01JDR8X9K2M4N6P8Q0R2S4T6V8",
  "state": "SUBMITTED",
  "amount_bdt": "25.00",
  "purpose": "decision_report_export"
}
```

**`GET /api/v1/applink/charges/{charge_id}` (200 OK — `UNKNOWN` vs settled `PAID`):**
```json
// While outcome is ambiguous after a provider timeout
{
  "charge_id": "chg_01JDR8X9K2M4N6P8Q0R2S4T6V8",
  "state": "UNKNOWN",
  "amount_bdt": "25.00",
  "purpose": "decision_report_export"
}

// After /applink/callbacks/caas/notification confirms settlement
{
  "charge_id": "chg_01JDR8X9K2M4N6P8Q0R2S4T6V8",
  "state": "PAID",
  "amount_bdt": "25.00",
  "purpose": "decision_report_export"
}
```

The mobile prototype keeps linking unavailable until a subscription price is disclosed.
A one-off payment requires a separate amount and purpose before the first charge request.
See [mobile prototype verification](MOBILE-DESIGN-REVIEW.md) for the current UI state.

## Recover an unresolved activation

The API retains the billing-number reservation if OTP verification could have reached Applink.
Use the carrier support channel to establish the outcome for the original verification reference.
Only an authorized database maintenance operator can record that evidence. Use parameter binding
in a private maintenance session to call
`mobile.resolve_applink_activation(attempt_id, carrier_case_id, match_identifier, verified_subscriber)`.
For an ambiguous verification, `match_identifier` is the original server-side OTP reference.
Use the exact carrier-issued subscriber ID as `verified_subscriber` when the case confirms OTP
verification. A null subscriber is for a definitive carrier finding that activation did not
occur. For a previously bound pending plan, pass its exact subscriber ID as the match identifier
and null only after the carrier confirms the plan never activated or is conclusively closed.
The function records the case and either queues a subscriber-specific lookup or releases the
reservation. Keep the case evidence and original reference in the approved private channel.

Migration `0027_mobile_pro_activation` checks legacy active billing addresses and subscriber
IDs before enforcing global uniqueness. Resolve any reported duplicate using carrier-confirmed
ownership and status under the existing maintenance process, then retry the migration.
Stop the previous version's signup writers before applying the migration and bringing up the
updated API.
Use a forward migration after the first versioned signup. Downgrading after that point would
discard consent or replay evidence and return control to the older verification flow.

## Environments & Live Provisioning Status

| Stage | Target |
|---|---|
| Local | Official mock Applink server (`.agents/skills/applink/scripts/mock-applink.mjs`); set `APPLINK_*_URL` to `http://127.0.0.1:8089/...` |
| Integration | Real platform, **Limited Production**: whitelisted numbers only (others get `E1343`, which looks like nothing happened) |
| Finale (16 Dec) | Production, live APIs |

### Provisioned Application (verified 26 Nov 2026)

| Item | Value |
|---|---|
| Portal App Name | `order_fit` (Secondary CaaS test draft: `orderfit` / `APP_019129`) |
| Application ID | `APP_019222` (Operator: Banglalink) |
| Approved APIs | **SMS** (shortcode `21213`, keyword `orderfit`), **Subscription** (OTP-based subscription enabled), **OTP** |
| SMS MO Webhook | `https://orderfit-api.onrender.com/applink/callbacks/sms/mo` |
| Subscription Webhook | `https://orderfit-api.onrender.com/applink/callbacks/subscription/notification` |
| USSD Status (**Blocked**) | Shared Banglalink shortcode `213` returned `This keyword is not available for the shortcode` across all tested 3-digit codes (`000`–`999`). USSD backend menu logic (`BE-08`) is implemented and tested against `mock-applink.mjs`, but live USSD requires Banglalink NOC support to allocate an unused subcode. |

First smoke test once `APPLINK_PASSWORD` is configured in server secrets: `ApplinkClient.base_size()` (`subscription/query-base`). It needs no subscriber and charges nothing. `E1313` = bad credentials, `E1303` = server IP not allowed.

### SMS event dispatch and reconciliation

A confirmed evaluation or a newly reviewable bundle queues a generic SMS in the same database
transaction as the event. The first base-case reserve breach in a sequence of evaluations for an
order takes precedence over the evaluation-ready text. Queued work is bound to the consenting Pro
activation. At dispatch, the worker checks carrier-confirmed entitlement and cancellation again
before contacting Applink. Cancellation can persist while an already authorized SMS is in flight.
The app's existing direct-send endpoint is a loopback mock aid.

Set the SMS MO and delivery-report callback URLs in the carrier portal and configure the trusted
callback source IPs. `STATUS` replies with a sign-in prompt. Applink acceptance and handset delivery
are separate observations. An early report can be correlated once the submission request ID is
saved. Unmatched reports are kept for at least one day to allow correlation. A delayed nonterminal
report does not replace a terminal report. The callback acknowledges durable storage and returns
HTTP 503 if storage is unavailable. Carrier redelivery after a 503 is a Limited Production check.

Use an authorized database inspection session for reconciliation. The following query shows queued,
suppressed, failed and uncertain attempts as well as carrier-accepted attempts and their delivery
evidence. A carrier timeout, missing request ID or interrupted worker can leave an `uncertain`
attempt. Review carrier evidence before any operator action. The worker never requeues it.

```sql
SELECT a.event_id, a.kind, a.created_at, a.submission, a.request_id,
       r.status AS delivery_status, r.reported_at
FROM mobile.applink_alert AS a
LEFT JOIN mobile.applink_delivery_report AS r ON r.request_id = a.request_id
WHERE a.business_id = '<business UUID>'
ORDER BY a.created_at DESC;
```

### Mock decision report purchase

The selected business is required via `X-Business-Id` in the app. The saved evaluation
UUID identifies the immutable revision. `GET /api/v1/applink/reports/{evaluation_id}`
returns the existing charge, or an owner-only quote with currency BDT, exact decimal
amount, masked billing number and an opaque consent version. A missing quote indicates
that the feature is unavailable for the caller or configuration.

`POST /api/v1/applink/charges` requires a UUID idempotency key and the quoted
`evaluation_id`, `purpose: "decision_report_export"` and `consent_version`.
Consent is a single-payment authorization. A stale quote returns 409.
`POST /api/v1/applink/charges/{charge_id}/otp` is owner-only and requires
a UUID idempotency key. Example states are `PENDING_OTP`, `SUBMITTED`,
`UNKNOWN`, `FAILED` and `PAID`. A lost response can be recovered by evaluation
UUID. Server-side uncertainty fences both carrier calls against redispatch.
Real CaaS remains disabled. Set the test amount, both loopback HTTP CaaS URLs,
and the replay key. Include the mock callback peer in `APPLINK_ALLOWED_SOURCE_IPS`.
A mock settlement notification uses the purchase's external and internal transaction IDs,
`S1000`, BDT, the exact `TotalAmount` and `paidAmount`, and a zero `balanceDue`.
The handler records allow-listed evidence before acknowledgment. The background worker
processes it, and flags conflicting evidence for reconciliation without blocking valid evidence.
A definitively expired OTP permits a fresh attempt with renewed consent after 30 seconds.

`GET /api/v1/applink/reports/{evaluation_id}/pdf` returns the paid revision as
an attachment to authenticated current members. It is available after Pro lapse.
Rendering is deterministic and retried on the next download if it fails.
An unpaid revision returns 409 and a revision outside the selected business returns 404.
