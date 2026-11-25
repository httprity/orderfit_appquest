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

## App-facing endpoints (proposed, SD-02)

Defined in `mobile/src/lib/api/applink.ts`:

| Method | Path | Notes |
|---|---|---|
| GET | `/api/v1/applink/subscription` | From the local mirror |
| POST | `/api/v1/applink/subscription/otp` | `{msisdn, consent_text}` → `{attempt_id, expires_at}`; referenceNo stays server-side |
| POST | `/api/v1/applink/subscription/otp/verify` | `{attempt_id, otp}` → subscription view |
| POST | `/api/v1/applink/subscription/cancel` | Unregister |
| POST | `/api/v1/applink/charges` | `{purpose}` → charge in `PENDING_OTP` (amount fixed server-side) |
| POST | `/api/v1/applink/charges/{id}/otp` | `{otp}` → `SUBMITTED` |
| GET | `/api/v1/applink/charges/{id}` | `PAID` only after the charging notification |

Planned mobile callback routes (reference stubs in `backend_legacy/orderfit/applink/callbacks.py`):
`/applink/callbacks/sms/mo`, `/sms/delivery-report`, `/ussd`, `/subscription/notification`, `/caas/notification`.

The mobile prototype keeps linking unavailable until a subscription price is disclosed.
A one-off payment requires a separate amount and purpose before the first charge request.
See [mobile prototype verification](MOBILE-DESIGN-REVIEW.md) for the current UI state.

## Environments

| Stage | Target |
|---|---|
| Local | Mock Applink server from the official skill; set `APPLINK_*_URL` to it |
| Integration | Real platform, **Limited Production**: whitelisted numbers only (others get `E1343`, which looks like nothing happened) |
| Finale (16 Dec) | Production, live APIs |

BE-03 will define mobile provider settings when it implements the adapter. The legacy
reference uses `APPLINK_APP_ID`, `APPLINK_PASSWORD` and one URL per service. An unset
service URL should keep that integration unavailable.

First smoke test once credentials arrive: `base_size()` (subscription query-base). It needs no
subscriber and charges nothing. `E1313` = bad credentials, `E1303` = server IP not allowed.
