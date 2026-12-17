# System design

OrderFit Mobile has a standalone FastAPI service and PostgreSQL database. The current
[backend](../../backend/README.md) provides health checks, Bearer sessions and order drafts. The
diagram describes the target design. AI proposes, a deterministic engine owns financial
figures, a durable PostgreSQL-backed worker runs background jobs, and writes are idempotent.
The original web implementation is available in Git history.

## First live milestone

On the standalone mobile API and database, a provisioned user signs in with a
password, saves an order with explicit dates, reviews and confirms its inputs,
and sees a persisted verdict from the server's financial engine. The approval
flow uses password step-up and stays in the sandbox.

The API supports self-service registration (`POST /api/v1/auth/mobile/signup` with persisted admission limits before password hashing and validated `business_name`), multi-business membership selection (`mobile/src/app/select-business.tsx`, clearing caches and navigation state on switch), session restore, and offline-first local sign-out (`mobile/src/lib/auth/session.tsx`, with generation guards against late responses). Applink OTP links a number for subscription and runs separately from OrderFit sign-in.

The [BE-11 endpoint inventory](MOBILE-API.md) maps the screens in this milestone
to the standalone API and identifies missing capabilities.

## Proposal page P5 · Technical architecture

An owner enters a dated order in the Expo app. Standalone FastAPI records the
draft in the business’s own PostgreSQL scope. At review, the backend resolves
the opening balance, cash reserve, and existing obligations from current
business records. Confirmation pins that exact input revision and snapshot hash.

Background evaluations and action dispatches run as durable PostgreSQL-backed
operations (`OperationView`, `ExecutionRunView`) with `Idempotency-Key`
deduplication. Only the workflow compute boundary invokes the pure deterministic
financial engine (`orderfit_mobile/engine/`), producing the persisted verdict,
shortfall, first reserve breach, and dated cash series. AI (`llm.py`) can
propose extracted facts and wording, but never computes financial figures or
calls Applink.

### User approval and sandbox execution boundary

Before any outgoing order action can run, an authorized role (`owner` or
`risk_officer`) must review the exact prepared action bundle (exact email
subject, body, and pinned order/evaluation revision) and authenticate with
password step-up (`POST /api/v1/auth/step-up` followed by
`POST /api/v1/businesses/{business_id}/bundles/{id}/approvals`). Stale order
versions or financial revisions block approval and execution (`409`). Execution
(`POST /api/v1/businesses/{business_id}/bundles/{id}/execute`) stays strictly in
the sandbox: the backend renders a `[SANDBOX]` preview and persists an immutable
execution receipt in PostgreSQL without sending real customer emails, bank
transfers, or lender requests.

```mermaid
flowchart LR
    Phone["Expo App (iOS, Android, Web)"]
    FP["Any Phone (USSD / SMS)"]

    subgraph Backend["Standalone FastAPI + Durable Worker"]
      API["FastAPI API (/api/v1, Bearer + Idempotency-Key)"]
      Worker["Durable Worker (operations + callbacks)"]
      Engine["Compute Boundary: Pure Financial Engine"]
      LLM["AI Layer (llm.py proposals only)"]
      AL["Server-Only Applink Adapter (applink/ + callbacks)"]
    end

    DB[("PostgreSQL (business-scoped state, mirrors, audit)")]
    Applink["Applink / Banglalink (HTTPS, static egress IP)"]

    Phone -- "HTTPS + Bearer token" --> API
    API --> DB
    Worker --> DB
    Worker --> Engine
    Worker --> LLM
    API --> AL
    Worker --> AL
    AL -- "JSON over HTTPS (appId + password)" --> Applink
    Applink -- "Callbacks (ACK S1000, enqueue job)" --> AL
    FP <--> Applink
```

## Boundaries

| Boundary | Rule | Enforced by |
|---|---|---|
| App ↔ API | Bearer session token in SecureStore; every write has an `Idempotency-Key`; the app does no financial arithmetic | `mobile/src/lib/api/client.ts`, BE-01 |
| API ↔ Applink | Only the server-side `applink/` adapter calls Applink and holds `applicationId`, `password`, `referenceNo`, `requestCorrelator`, and `subscriberId` | Code review, QA-05 |
| Engine / AI ↔ Applink | Engine and AI modules never import the Applink adapter | Architecture tests as modules land |
| Compute boundary | Workflows call the deterministic engine through one compute boundary; no formula copies in Expo or routes | `backend/orderfit_mobile/engine/`, BE-02 |
| Approval & sandbox | Order actions require exact-bundle review + password step-up and execute in sandbox only; real money is limited to user-consented, OTP-authorized Applink subscription and CaaS charges | `backend/orderfit_mobile/services/bundles.py`, [APPLINK-INTEGRATION.md](APPLINK-INTEGRATION.md) |

## Proposal page P6 · Applink APIs and flows

Aligned with the app-facing contract in [APPLINK-INTEGRATION.md](APPLINK-INTEGRATION.md) (`SD-02`) and [mobile/src/lib/api/applink.ts](../../mobile/src/lib/api/applink.ts).

### Consented OTP-to-subscription flow

1. **Sign in to OrderFit:** The owner signs in with email and password (`POST /api/v1/auth/mobile/signin`) to obtain a business-scoped Bearer session. Applink OTP never acts as login or grants business access.
2. **Disclose terms and capture consent (`SD-01` gate):** Only `owner` or `risk_officer` may initiate linking (other roles receive `403 APPLINK_FORBIDDEN`). The Plan screen displays the plan name (`OrderFit Pro`), BDT amount, billing frequency (`monthly`), and consent wording before enabling OTP requests. Both the mobile UI (`hasDisclosedPrice`) and backend (`409 APPLINK_PRICE_TBD`) block OTP requests while `amount_bdt` is `"TBD"` (or `409 APPLINK_UNAVAILABLE` when Applink service URLs are unconfigured).
3. **Request OTP:** The app calls `POST /api/v1/applink/subscription/otp` (`{msisdn, consent_text}` + required `Idempotency-Key` UUID). The backend normalizes the Banglalink MSISDN (`01XXXXXXXXX`, `8801XXXXXXXXX`, or `+8801XXXXXXXXX`), persists consent evidence (`user_id`, `business_id`, `msisdn_hash`, masked `msisdn_display`, `channel="app"`, `consent_text`, `disclosed_amount_bdt`, `disclosed_frequency`, `recorded_at`) **before** calling Applink `/otp/request`, keeps `referenceNo` server-side, and returns an opaque `{attempt_id, expires_at}` (default TTL 300s / 5 min; rate-limited per MSISDN and IP/user with `429 RATE_LIMITED`).
4. **Verify OTP:** The owner enters the 6-digit PIN; the app calls `POST /api/v1/applink/subscription/otp/verify` (`{attempt_id, otp}` + `Idempotency-Key` UUID, capped at 5 attempts per `attempt_id`; `410 OTP_EXPIRED`, `409 OTP_ATTEMPTS_EXCEEDED`, `422 OTP_INVALID`). The backend updates the local mirror (`REG_PENDING` or `REGISTERED`/`TRIAL` per provider response) and awaits/reconciles `/applink/callbacks/subscription/notification` or the scheduled `base_size` sweep.
5. **Read entitlement:** Any business member reads `GET /api/v1/applink/subscription` from OrderFit's local PostgreSQL mirror (`SubscriptionView.state`), never calling Applink on sign-in or screen load. Pro features unlock **only** when `state` is `REGISTERED` or `TRIAL` with `confirmed_at` set from provider evidence.

### Operational contract (OTP, SMS, USSD, CaaS)

| Channel / API | Allowed actions | Observable result and verification | Recovery |
|---|---|---|---|
| **OTP** (`/otp/request`, `/otp/verify` via `/applink/subscription/otp`, `/otp/verify`, `/cancel`) | `owner` / `risk_officer` only (`Idempotency-Key` UUID required; blocked while `SD-01` price is `"TBD"`). Record consent before `/otp/request`; verify 6-digit PIN against `attempt_id` (5 attempts max, 300s TTL); opt out via `/subscription/cancel`. | App receives opaque `{attempt_id, expires_at}` (`referenceNo` stays server-side) and `SubscriptionView` (`REG_PENDING` → `REGISTERED` / `TRIAL` with `confirmed_at`). Active entitlement is verified solely from OrderFit's local PostgreSQL mirror (`GET /api/v1/applink/subscription`). | Rate-limit requests (`429 RATE_LIMITED` + `Retry-After`) and cap verify attempts. On `410 OTP_EXPIRED` or `409 OTP_ATTEMPTS_EXCEEDED`, request a fresh `attempt_id`. Reconcile `REG_PENDING` or `INITIAL` via `/subscription/notification` or `base_size` sweep before unlocking features. |
| **SMS** (`/sms/send`, MO, delivery reports) | Send concise alerts (reserve breach, approval needed, evaluation ready) to consented subscribers; process inbound MO keywords `STATUS`, `STOP`, and `UNSUB` via `/applink/callbacks/sms/mo`. | Outbound alerts are persisted and correlated with `/applink/callbacks/sms/delivery-report` (`requestId`). `STOP`/`UNSUB` immediately updates the local subscription mirror to `UNREGISTERED` and halts further alerts. | Deduplicate inbound MO messages and delivery reports by provider ID (`requestId`). Preserve unknown delivery outcomes without retrying blindly; verify opt-out state in the local mirror before any subsequent send. |
| **USSD** (`/ussd/send`, USSD callback `/applink/callbacks/ussd`) | Serve view-only feature-phone menus (≤160 chars per screen, `0` goes back/exits: latest order verdict, today's cash headroom, plan status) and subscription opt-in/opt-out. Order approvals stay in the app behind password step-up. | Return `mt-cont` / `mt-fin` screen responses via `/ussd/send` for the active session; verify plan changes against the local subscription mirror (`REGISTERED` / `UNREGISTERED`). | Deduplicate callbacks by `sessionId + ussdOperation`. Expire stale USSD sessions cleanly and return to the main menu on a fresh `*CODE#` dial. Keep any plan change pending until provider confirmation arrives. |
| **CaaS** (`/caas/direct/debit` → `/caas/otp/verify`, charging notification; `/applink/charges*`) | `owner` / `risk_officer` only (`Idempotency-Key` UUID required; blocked while `SD-01` purpose/amount is `"TBD"`). Client sends `{purpose}` only; server resolves `amount_bdt` from `SD-01` catalogue, persists `externalTrxId` before step 1 (`P1003` = OTP sent, nothing charged), stores `requestCorrelator` server-side, and sends it as `referenceNo` in step 2. | Persists `ChargeView` state machine: `PENDING_OTP` → `SUBMITTED` → `PAID` \| `FAILED` \| `UNKNOWN`. `PAID` is recorded and the one-off paid action unlocked **only** after `/applink/callbacks/caas/notification` (or reconciliation) confirms final settlement and matching `amount_bdt` for `externalTrxId`. | On step-1 or step-2 timeout/ambiguous failure, persist `UNKNOWN` and return `ChargeView` so the app shows a neutral warning ("Outcome unknown — checking with carrier. Do not retry payment") and polls `GET /api/v1/applink/charges/{charge_id}`. **Never** re-run step 1 for an `UNKNOWN` charge; resolve via `/caas/notification` or reconciliation. |

### Provider evidence, callbacks, and identity boundaries

- **Entitlement and settlement evidence:** Subscription entitlement (`REGISTERED`, `TRIAL`, `TEMPORARY_BLOCKED`, `UNREGISTERED`, vs non-entitled `NOT_LINKED`, `INITIAL`, `REG_PENDING`) comes strictly from OrderFit's PostgreSQL mirror updated by `/applink/callbacks/subscription/notification` and scheduled reconciliation sweeps (`base_size`). CaaS settlements (`PAID` vs `FAILED`) are recognized **only** from `/applink/callbacks/caas/notification` (or reconciliation) matching `externalTrxId` and `amount_bdt`.
- **Callback handling and reconciliation:** All five callback routes (`/applink/callbacks/sms/mo`, `/applink/callbacks/sms/delivery-report`, `/applink/callbacks/ussd`, `/applink/callbacks/subscription/notification`, `/applink/callbacks/caas/notification`) restrict access to Applink egress IPs, redact `password` from subscriber notifications before logging/storage, persist a durable idempotent job keyed by provider ID (`requestId` / `externalTrxId` / `sessionId + ussdOperation`), and immediately return HTTP `200 {"statusCode":"S1000","statusDetail":"Success"}` so the provider does not retry-storm.
- **Boundary between sign-in, Applink linking, and simulated order actions:** OrderFit sign-in (`POST /api/v1/auth/mobile/signin`) authenticates a user's business membership and issues a Bearer session; Applink OTP only links a Banglalink MSISDN for billing/alerts and never issues a session or grants business access; simulated order actions (`POST /bundles/{id}/approvals` + `/execute`) require an authenticated OrderFit session, a confirmed input revision, and password step-up approval, and remain `[SANDBOX]`-only and independent of Applink state.

### Evidence tiers and current status

| Area | Evidence tier | Current state & tracking |
|---|---|---|
| Standalone API, engine, approval & sandbox | **Implemented (unit/API/OpenAPI verified; Docker PG re-run pending)** | `backend/orderfit_mobile/` routes (`/health`, `/ready`, `/auth/mobile/*`, `/orders/*`, `/operations/*`, `/evaluations/*`, `/bundles/*`, `/obligations/*`, `/cash-*`, `/cheques/*`) up to `0022_mobile_order_recovery` and [MOBILE-API.md](MOBILE-API.md). Disposable PostgreSQL re-verification at `0022` awaits a running Docker daemon. |
| Mobile UI & Plan `TBD` pricing gate | **Typecheck & availability verified; native device/EAS pending** | Expo web verification at 360×800 in [MOBILE-DESIGN-REVIEW.md](MOBILE-DESIGN-REVIEW.md); `tsc --noEmit` and `check-availability.mjs` pass; Plan blocks OTP while subscription price is `"TBD"`. Native iOS/Android device and EAS build checks remain open. |
| App-facing Applink routes & callbacks | **Mounted in `backend/orderfit_mobile/` (`0021_mobile_applink`, mocked tests)** | Mounted in [applink.py](../../backend/orderfit_mobile/api/routes/applink.py) (`/api/v1/applink/*`) and [callbacks.py](../../backend/orderfit_mobile/applink/callbacks.py) (`/applink/callbacks/*`), aligned with [mobile/src/lib/api/applink.ts](../../mobile/src/lib/api/applink.ts) and [APPLINK-INTEGRATION.md](APPLINK-INTEGRATION.md); gated by `SD-01` pricing (`"TBD"`) and provider configuration. |
| Live / Limited Production Applink | **Limited Production evidence: Pending** | Not yet run (`SD-04`, `QA-04`); awaits SP account, app approval, static egress IP, whitelisted MSISDN, and end-to-end Limited Production verification. |

## Mobile app structure

```
mobile/src/
  app/                 Expo Router routes (screens only)
    sign-in.tsx
    sign-up.tsx
    select-business.tsx
    (tabs)/            Overview · Orders · Cash · More
    deals/             new, [id], [id]/negotiate
    plan/              subscription, link number (OTP), pay (CaaS)
  components/          shared UI
  lib/
    config.ts          API mode and platform URL; web uses same-origin /api proxy
    api/               client, generated types, orderfit + applink endpoints
    auth/              Native SecureStore Bearer token; web HttpOnly cookie session
    mock/              synthetic data for mock mode
```
