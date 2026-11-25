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

An owner enters a dated order in the Expo app. FastAPI records the draft in
the business’s own PostgreSQL scope. At review, the backend resolves the
opening balance and the cash reserve from current business records. Confirmation
pins that exact revision. The financial engine produces the verdict and dated
cash series. The app can show the first reserve breach and the size of the
shortfall using persisted engine output.

A person must review the exact change and verify their password before a
simulated customer email can run. The worker and database preserve the dispatch
identity and its audit record across retries. AI can propose facts and wording.
The financial engine computes figures and the user supplies approval.

```mermaid
flowchart LR
    subgraph Phone
      App[React Native app<br/>Expo, iOS + Android]
    end
    FP[Any phone<br/>USSD / SMS]
    subgraph Backend[OrderFit backend]
      API[FastAPI API]
      Worker[Durable worker]
      Engine[Pure financial engine]
      LLM[llm.py proposals]
      AL[applink/ client + callbacks]
    end
    DB[(PostgreSQL)]
    Applink[Applink / Banglalink]

    App -- HTTPS, Bearer token --> API
    API --> DB
    Worker --> DB
    Worker --> Engine
    Worker --> LLM
    API --> AL
    Worker --> AL
    AL -- JSON over HTTPS, static IP --> Applink
    Applink -- callbacks --> AL
    FP <--> Applink
```

## Boundaries

| Boundary | Rule | Enforced by |
|---|---|---|
| App ↔ API | Bearer session token in SecureStore; every write has an `Idempotency-Key`; the app does no financial arithmetic | `mobile/src/lib/api/client.ts`, BE-01 |
| API ↔ Applink | The server-side Applink client owns provider calls and credentials | Code review, QA-05 |
| Engine / AI ↔ Applink | Engine and agent code never import the Applink adapter | Architecture tests when those modules land |
| Engine ↔ everything | Workflows call the engine through one compute boundary | Architecture tests when those modules land |
| Money movement | Order actions stay sandbox-only. The only real money is the Applink subscription and CaaS charges, both user-consented and OTP-authorised | APPLINK-INTEGRATION.md rules |

## Proposal page P6 · Applink APIs and flows

The first integration target is OTP-linked subscription. An owner signs in to
OrderFit, sees the plan terms, and consents before the backend requests an OTP.
After the owner enters the OTP, the backend verifies the attempt and updates
the plan from provider subscription evidence. The app reads entitlement from
OrderFit. SMS and USSD extend access to consenting users on feature phones.
CaaS covers a separately disclosed one-off action.

| Job | Allowed actions | Observable result and verification | Recovery |
|---|---|---|---|
| Link a number and activate the plan | Record consent, request OTP, verify against the saved attempt, process subscription notifications | Attempt status in the app. Active entitlement comes from the subscription mirror updated by provider evidence. | Bound request and verify attempts. After expiry, request a fresh OTP. Reconcile unknown subscription status before acting on it. |
| Send SMS alerts and handle replies | Send a concise alert to an opted-in number. Handle `STATUS`, `STOP`, and `UNSUB`. | Persist the outbound alert and correlate delivery reports. Record the subscription state after an opt-out. | Deduplicate inbound messages and delivery reports. Preserve unknown delivery outcomes and honor opt-out before further alerts. |
| Serve the USSD menu | Reply to a linked subscriber with a minimal order or cash summary and plan controls. | Return a menu response for the current session and verify action results in the subscription mirror. | Expire the session. Return to the main menu on a fresh request, and keep a plan change pending if provider state is unclear. |
| Charge for a named one-off action through CaaS | Disclose the amount, persist a charge identity, request direct debit, and verify the OTP against the saved reference. | Persist pending, submitted, paid, failed, or unknown state. Verify amount and final status using the charging notification before unlocking the action. | On timeout, preserve the charge and reconcile against the notification. An expired or incorrect OTP follows the provider’s same-reference flow where supported. |

This page is a proposal draft. App-facing route agreement, prices, provider
provisioning, and Limited Production verification remain tracked under SD-01,
SD-02, and SD-04. [Applink integration](APPLINK-INTEGRATION.md)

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
