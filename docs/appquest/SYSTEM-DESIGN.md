# System design

OrderFit Mobile has a standalone FastAPI service and PostgreSQL database. The current
[scaffold](../../backend/README.md) provides health checks and a migration baseline. The
diagram describes the target design. AI proposes, a deterministic engine owns financial
figures, a durable PostgreSQL-backed worker runs background jobs, and writes are idempotent.
The legacy implementation in `backend_legacy/` is a reference for ports.

## Components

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

## Operational contract (from the reference design)

Every automated action is written down as: **job → allowed actions → observable result →
verification → recovery**. Example for a CaaS charge:

| Step | CaaS one-off payment |
|---|---|
| Job | Take a pre-disclosed BDT amount for one named action |
| Allowed actions | Persist charge row, call `/caas/direct/debit`, then `/caas/otp/verify` with the user's OTP |
| Observable result | Charge row `PENDING_OTP → SUBMITTED → PAID/FAILED/UNKNOWN` |
| Verification | Charging notification with `statusCode S1000` and `paidAmount` covering the amount |
| Recovery | Timeout → `UNKNOWN`, wait for the notification; `E1850` → re-prompt the same reference; never re-run step 1 |

Pantha writes the same table for OTP linking, SMS alerts and the USSD menu (SD-03).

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
