# System design

OrderFit Mobile has a standalone FastAPI service and PostgreSQL database. The current
[backend](../../backend/README.md) provides health checks, Bearer sessions and order drafts. The
diagram describes the target design. AI proposes, a deterministic engine owns financial
figures, a durable PostgreSQL-backed worker runs background jobs, and writes are idempotent.
The legacy implementation in `backend_legacy/` is a reference for ports.

## First live milestone

On the standalone mobile API and database, a provisioned user signs in with a
password, saves an order with explicit dates, reviews and confirms its inputs,
and sees a persisted verdict from the server's financial engine. The approval
flow uses password step-up and stays in the sandbox.

Provision demo users with one business membership each. The API checks current
membership on business requests and supports session restore and server-side
sign-out. Self-service registration and business selection will have their own
mobile flows. Applink OTP links a number for subscription and runs separately from
OrderFit sign-in.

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
password step-up (`POST /bundles/{id}/approvals`). Stale order versions or
financial revisions block approval and execution (`409`). Execution
(`POST /bundles/{id}/execute`) stays strictly in the sandbox: the backend
renders a `[SANDBOX]` preview and persists an immutable execution receipt in
PostgreSQL without sending real customer emails, bank transfers, or lender
requests.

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

### Consented OTP-to-subscription flow

1. **Sign in to OrderFit:** The owner signs in with email and password (`POST /api/v1/auth/mobile/signin`) to obtain a business-scoped Bearer session. Applink OTP never acts as login.
2. **Disclose terms and capture consent:** The Plan screen displays the plan name, BDT amount, billing frequency, and consent wording before enabling OTP requests (linking stays blocked while price is TBD).
3. **Request OTP:** The app calls `POST /api/v1/applink/subscription/otp` (`{msisdn, consent_text}` + `Idempotency-Key`). The backend records consent (who, when, channel, wording, amount), calls Applink `/otp/request`, keeps `referenceNo` server-side, and returns an opaque `{attempt_id, expires_at}`.
4. **Verify OTP:** The owner enters the PIN; the app calls `POST /api/v1/applink/subscription/otp/verify` (`{attempt_id, otp}`). The backend verifies against the saved attempt and awaits/reconciles provider subscriber notification evidence.
5. **Read entitlement:** The app reads `GET /api/v1/applink/subscription` from OrderFit's local PostgreSQL mirror (`SubscriptionView.state`), never calling Applink on sign-in or screen load.

### Operational contract (OTP, SMS, USSD, CaaS)

| Channel / API | Allowed actions | Observable result and verification | Recovery |
|---|---|---|---|
| **OTP** (`/otp/request`, `/otp/verify`) | Record explicit consent, request OTP for a Banglalink MSISDN, and verify PIN against a saved `attempt_id` to link a number and activate subscription. | App receives opaque `attempt_id` and `expires_at` (`referenceNo` stays server-side). Active entitlement is confirmed only via the local subscription mirror updated by provider evidence. | Rate-limit requests (per number/IP) and verify attempts (per reference). After expiry, request a fresh OTP; reconcile `REG_PENDING` or unknown status before unlocking features. |
| **SMS** (`/sms/send`, MO, delivery reports) | Send concise alerts (reserve breach, approval needed, evaluation ready) to opted-in numbers; process inbound MO keywords `STATUS`, `STOP`, and `UNSUB`. | Outbound alerts are persisted and correlated with delivery reports. `STOP`/`UNSUB` immediately updates the local subscription mirror and halts further alerts. | Deduplicate inbound MO messages and delivery reports by provider ID. Preserve unknown delivery outcomes without retrying blindly; honor opt-out before any subsequent send. |
| **USSD** (`/ussd/send`, USSD callback) | Serve view-only feature-phone menus (≤160 chars: latest order verdict, today's cash headroom, plan status) and subscription opt-in/opt-out controls. Order approvals remain in the app behind password step-up. | Return `mt-cont` / `mt-fin` screen responses via `/ussd/send` for the active session; verify plan changes against the local subscription mirror. | Expire stale sessions cleanly and return to the main menu on a fresh `*CODE#` dial. Keep any plan change pending until provider confirmation arrives. |
| **CaaS** (`/caas/direct/debit`, `/caas/otp/verify`, charging notification) | Disclose exact BDT amount and purpose before step 1; persist `externalTrxId` and request direct debit (`P1003` = OTP sent, nothing charged); verify OTP in step 2 using server-stored `requestCorrelator` as `referenceNo`. | Persist `PENDING_OTP` → `SUBMITTED` → `PAID` \| `FAILED` \| `UNKNOWN`. `PAID` is recorded and the one-off action unlocked **only** after the charging notification confirms amount and final status. | On step-1 or step-2 timeout, mark `UNKNOWN` and **never** re-run step 1; reconcile against the charging notification. Expired/invalid OTP follows the provider's same-reference flow where supported. |

### Provider evidence, callbacks, and identity boundaries

- **Entitlement and settlement evidence:** Subscription entitlement (`REGISTERED`, `TRIAL`, `UNREGISTERED`, etc.) comes from OrderFit's PostgreSQL mirror updated by `/applink/callbacks/subscription/notification` and scheduled reconciliation sweeps (`base_size`). CaaS settlements are recognized only from `/applink/callbacks/caas/notification`.
- **Callback handling and reconciliation:** All five callback routes (`/sms/mo`, `/sms/delivery-report`, `/ussd`, `/subscription/notification`, `/caas/notification`) restrict access to Applink egress IPs, redact `password` from subscriber notifications before logging/storage, persist a durable idempotent job (`requestId` / `externalTrxId` / `sessionId + ussdOperation`), and immediately return HTTP 200 `{"statusCode":"S1000","statusDetail":"Success"}` so the provider does not retry-storm.
- **Boundary between sign-in, Applink linking, and order actions:** OrderFit sign-in authenticates a user's business membership; Applink OTP links a phone number for billing/alerts and never grants business access; simulated order actions require an authenticated OrderFit session, confirmed input revision, and password step-up approval.

### Status and evidence

| Area | Current state | Evidence / tracking |
|---|---|---|
| Standalone API, engine, approval & sandbox | **Implemented** | `backend/orderfit_mobile/` routes (`/health`, `/ready`, `/auth/mobile/*`, `/orders/*`, `/evaluations/*`, `/bundles/*`) and [MOBILE-API.md](MOBILE-API.md). |
| Mobile UI & Plan price-TBD gate | **Mock-verified** | Expo web verification at 360×800 in [MOBILE-DESIGN-REVIEW.md](MOBILE-DESIGN-REVIEW.md); Plan blocks OTP while subscription price is TBD. |
| App-facing Applink routes & callbacks | **Proposed (SD-02)** | [mobile/src/lib/api/applink.ts](../../mobile/src/lib/api/applink.ts), [APPLINK-INTEGRATION.md](APPLINK-INTEGRATION.md), and `backend_legacy/orderfit/applink/callbacks.py` reference stubs. |
| Live / Limited Production Applink | **Pending (SD-04, BE-05..BE-08)** | Awaits SP account, app approval, static egress IP, whitelisted MSISDN, and end-to-end Limited Production verification. |

## Mobile app structure

```
mobile/src/
  app/                 Expo Router routes (screens only)
    sign-in.tsx
    (tabs)/            Overview · Orders · Cash · More
    deals/             new, [id], [id]/negotiate
    plan/              subscription, link number (OTP), pay (CaaS)
  components/          shared UI
  lib/
    config.ts          EXPO_PUBLIC_API_URL, EXPO_PUBLIC_DATA_MODE (mock | live)
    api/               client, generated types, orderfit + applink endpoints
    auth/              SecureStore token, session provider
    mock/              synthetic data for mock mode
```
