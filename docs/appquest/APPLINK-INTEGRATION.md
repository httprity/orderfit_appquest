# Applink integration

Source of truth for API shapes: Applink's published docs (dev.applink.com.bd) and the official
Applink skill. This file records how OrderFit uses each API. Prices and final scope: **SD-01**.

## The mapping (proposal, keeps the product idea unchanged)

| API | OrderFit use | Channel | Tasks |
|---|---|---|---|
| **OTP** (`/otp/request`, `/otp/verify`) | Link the owner's Banglalink number to their OrderFit account. Verifying the PIN **activates the subscription**. It is not a login | App → backend | BE-05, FE-09 |
| **Subscription** (`/subscription/send`, notifications) | "OrderFit Pro", a monthly BDT plan. Opt in via app (OTP), USSD or SMS keyword; opt out equally easily in every channel. Local mirror gates Pro features | App, USSD, SMS | BE-05, FE-09 |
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
3. **Entitlement comes from our mirror**, updated by the subscriber notification and a
   scheduled reconciliation sweep. No Applink call on sign-in or page load.
4. **CaaS is two-step.** `P1003` from step 1 means the OTP was sent and nothing was charged.
   Persist `externalTrxId` before sending; store `requestCorrelator`; step 2 sends it as
   `referenceNo`. Settle only from the charging notification. A timeout is UNKNOWN: never
   re-run step 1.
5. **Consent before register, disclosure before charge.** Record who, when, channel, wording
   shown and amount. Unsubscribe in every channel.
6. **Callbacks ACK first** (`{"statusCode":"S1000","statusDetail":"Success"}`), then work in
   the worker. Idempotent. Restrict to Applink IPs. The subscriber notification contains our
   `password`: drop it before logging or storing.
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
| `POST` | `/api/v1/applink/subscription/otp` | `owner`, `risk_officer` | **Required (UUID)** | Records consent and requests OTP; `referenceNo` stays server-side; blocked while `SD-01` price is `TBD` |
| `POST` | `/api/v1/applink/subscription/otp/verify` | `owner`, `risk_officer` | **Required (UUID)** | Verifies 6-digit OTP against `attempt_id`; updates local mirror (`REG_PENDING` or `REGISTERED`/`TRIAL` per provider response) |
| `POST` | `/api/v1/applink/subscription/cancel` | `owner`, `risk_officer` | **Required (UUID)** | Unregisters subscription via Applink and updates local mirror |
| `POST` | `/api/v1/applink/charges` | `owner`, `risk_officer` | **Required (UUID)** | CaaS step 1 (`/caas/direct/debit`); `amount_bdt` resolved server-side from `SD-01` catalogue; blocked while `TBD` |
| `POST` | `/api/v1/applink/charges/{charge_id}/otp` | `owner`, `risk_officer` | **Required (UUID)** | CaaS step 2 (`/caas/otp/verify`); transitions `PENDING_OTP` → `SUBMITTED` (or `UNKNOWN` on timeout) |
| `GET` | `/api/v1/applink/charges/{charge_id}` | Any business member | No | Reads persisted `ChargeView`; app polls while state is `PENDING_OTP`, `SUBMITTED`, or `UNKNOWN` |

All endpoints require a valid OrderFit `Authorization: Bearer <token>` session. Unauthorized roles receive `403 APPLINK_FORBIDDEN`. Missing or invalid Bearer tokens receive `401 UNAUTHENTICATED` / `401 SESSION_EXPIRED`.

### 2. Consent text, `SD-01` pricing gate, and OTP expiry

- **Explicit `SD-01` pricing gate:** Until `SD-01` freezes the monthly BDT plan price, one-off CaaS BDT amount(s), and purpose catalogue, `SubscriptionView.plan.amount_bdt` and `ChargeView.amount_bdt` return `"TBD"`. Both the mobile UI (`hasDisclosedPrice`) and the backend (`409 APPLINK_PRICE_TBD`) MUST reject `POST /applink/subscription/otp` and `POST /applink/charges` while the price is `"TBD"` or Applink service URLs are unconfigured (`409 APPLINK_UNAVAILABLE`).
- **Consent capture (`POST /applink/subscription/otp`):**
  - Request must include a valid Banglalink `msisdn` (accepted as `01XXXXXXXXX`, `8801XXXXXXXXX`, or `+8801XXXXXXXXX`, normalized server-side) and non-empty `consent_text` containing the disclosed plan name, BDT amount, and billing frequency shown to the user.
  - The backend persists the consent evidence (`user_id`, `business_id`, `msisdn_hash`, masked `msisdn_display`, `channel="app"`, `consent_text`, `disclosed_amount_bdt`, `disclosed_frequency`, `recorded_at`) **before** calling Applink `/otp/request`.
- **CaaS disclosure (`POST /applink/charges`):**
  - Request passes `{ "purpose": "<purpose_code>" }`; the server resolves the exact BDT amount from the `SD-01` catalogue (never trusting a client-supplied amount) and rejects unknown or unpriced purposes (`422 INVALID_INPUT` or `409 APPLINK_PRICE_TBD`).
- **OTP expiry & rate limits:**
  - `POST /applink/subscription/otp` returns `{ "attempt_id": "<uuid>", "expires_at": "<ISO-8601 UTC>" }` with a server-enforced TTL (default **300 seconds / 5 minutes**).
  - OTP requests are rate-limited per MSISDN and per IP/user (`429 RATE_LIMITED` with `Retry-After`).
  - Verification attempts are capped per `attempt_id` (default **5 attempts**). Expired attempts return `410 OTP_EXPIRED`; exhausted attempts return `409 OTP_ATTEMPTS_EXCEEDED`. After expiry or exhaustion, the user must request a fresh `attempt_id`.

### 3. Error envelope & idempotent request replay

- **Standard error envelope** (matches `backend/orderfit_mobile/errors.py` and `mobile/src/lib/api/client.ts`):
  ```json
  {
    "error": {
      "code": "APPLINK_PRICE_TBD",
      "message": "Subscription pricing is not yet confirmed. Linking is unavailable."
    }
  }
  ```
- **Safe error codes** (credentials, `password`, `referenceNo`, `requestCorrelator`, `subscriberId`, and raw provider `E13xx` codes are never returned to the app):
  - `401 UNAUTHENTICATED` / `SESSION_EXPIRED`
  - `403 APPLINK_FORBIDDEN`
  - `404 NOT_FOUND`
  - `409 APPLINK_PRICE_TBD` / `APPLINK_UNAVAILABLE` / `IDEMPOTENCY_CONFLICT` / `INVALID_STATE` / `OTP_ATTEMPTS_EXCEEDED`
  - `410 OTP_EXPIRED`
  - `422 INVALID_INPUT` / `OTP_INVALID`
  - `429 RATE_LIMITED` (with `Retry-After` header)
  - `502 PROVIDER_ERROR` / `504 PROVIDER_TIMEOUT` (for OTP request; CaaS timeouts persist `UNKNOWN` on the charge and return `ChargeView` so the client polls instead of retrying step 1)
- **Idempotent replay:**
  - Every `POST` endpoint requires `Idempotency-Key: <UUID>` (`422 INVALID_INPUT` if missing).
  - Replaying the same `(business_id, user_id, route, Idempotency-Key)` with an identical canonical JSON body returns the originally stored HTTP status and JSON body **without** re-invoking Applink.
  - Reusing the same `Idempotency-Key` with a different JSON body returns `409 IDEMPOTENCY_CONFLICT`.

### 4. Entitlement, settlement evidence, pending/unknown display, and reconciliation

- **Subscription entitlement:**
  - Entitlement comes strictly from OrderFit's PostgreSQL mirror (`GET /api/v1/applink/subscription`).
  - Pro features are unlocked **only** when `state` is `REGISTERED` or `TRIAL` (with `confirmed_at` set from provider evidence).
  - `REG_PENDING` and `INITIAL` are non-entitled intermediate states; the UI displays a pending confirmation state until `/applink/callbacks/subscription/notification` or the scheduled `base_size` reconciliation sweep confirms `REGISTERED` or `TRIAL`.
  - `TEMPORARY_BLOCKED` displays a warning/blocked state and gates Pro features; `UNREGISTERED` clears entitlement and allows re-linking.
- **Charge settlement evidence & `UNKNOWN` handling:**
  - `ChargeState` transitions: `PENDING_OTP` (step 1 `P1003` — nothing charged) → `SUBMITTED` (step 2 OTP verified) → `PAID` | `FAILED`.
  - `PAID` is recorded **only** when `/applink/callbacks/caas/notification` (or reconciliation) confirms final settlement and matching `amount_bdt` for `externalTrxId`.
  - On step-1 or step-2 timeout/ambiguous network failure, the charge transitions to `UNKNOWN`. The UI displays a neutral/warning "Outcome unknown — checking with carrier. Do not retry payment" message and polls `GET /api/v1/applink/charges/{id}` until `/caas/notification` or reconciliation resolves it to `PAID` or `FAILED`. **Never** re-run step 1 for an `UNKNOWN` charge.
- **Callbacks & reconciliation:**
  - Planned mobile callback routes (reference stubs in `backend_legacy/orderfit/applink/callbacks.py`): `/applink/callbacks/sms/mo`, `/applink/callbacks/sms/delivery-report`, `/applink/callbacks/ussd`, `/applink/callbacks/subscription/notification`, `/applink/callbacks/caas/notification`.
  - All callbacks restrict access to Applink egress IPs, redact `password` before logging/storage, persist an idempotent job keyed by provider ID (`requestId` / `externalTrxId` / `sessionId + ussdOperation`), and immediately return HTTP `200 {"statusCode":"S1000","statusDetail":"Success"}`.
  - Inbound `SMS MO` (`STOP`/`UNSUB`), `USSD` opt-out, `subscription/notification`, and `base_size` sweeps update the local subscription mirror atomically.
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
  "confirmed_at": null
}
```

**`POST /api/v1/applink/subscription/otp` (409 Conflict — gated while `SD-01` price is `TBD`):**
```json
{
  "error": {
    "code": "APPLINK_PRICE_TBD",
    "message": "Subscription pricing is not yet confirmed. Linking is unavailable."
  }
}
```

**`POST /api/v1/applink/subscription/otp` (201 Created — once `SD-01` price is confirmed, e.g. `"99.00"`):**
```json
// Request (with Authorization: Bearer <token>, Idempotency-Key: 550e8400-e29b-41d4-a716-446655440000)
{
  "msisdn": "01712345678",
  "consent_text": "I agree to subscribe to OrderFit Pro at ৳99.00/monthly via Banglalink."
}

// Response
{
  "attempt_id": "8b7a9c10-3e4f-4a12-9c01-1234567890ab",
  "expires_at": "2026-12-01T10:05:00Z"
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
  "purpose": "decision_report_export"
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

## Environments & Live Provisioning Status

| Stage | Target |
|---|---|
| Local | Official mock Applink server (`~/.claude/skills/applink/scripts/mock-applink.mjs`); set `APPLINK_*_URL` to `http://127.0.0.1:8089/...` |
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

### Outbound IP Allowlist & `E1303` Diagnosis (verified 27 Nov 2026)

- **Observed live test (`APP_019222` -> `https://api.applink.com.bd/subscription/query-base`):**
  - TLS handshake, JSON payload schema, and `APP_019222` credential authentication **all succeeded**.
  - Applink returned `E1303: IP address, which the request originates from, is not listed withing the allowed-host-address list`.
- **Hosted Render outbound IP ranges (`orderfit-api` / `srv-dc2uqhd9fdbs73fd7b0g`, Singapore, Free tier):**
  - Shared region outbound CIDRs verified from Render Dashboard **Connect -> Outbound IP Addresses**: **`74.220.52.0/24`** and **`74.220.60.0/24`**.
  - No Dedicated/Static Outbound IP is attached on the Free plan (`Create a Dedicated IP` is gated to paid Render instances).
- **Required Banglalink allowlist actions (no bypasses):**
  1. Register both **`74.220.52.0/24`** and **`74.220.60.0/24`** in Banglalink Applink Portal `Allowed Host Address(es)` (or request Banglalink NOC to allowlist both Singapore CIDRs on `APP_019222`), **or**
  2. Provision a Render Dedicated Outbound IP (`Create a Dedicated IP` on a paid Render instance) and register that single static IPv4 in Applink Portal `Allowed Host Address(es)`.
  3. Confirm SP Account + Application approval emails for `APP_019222` before re-running `ApplinkClient.base_size()`, non-chargeable SMS, and whitelisted OTP smoke tests.
