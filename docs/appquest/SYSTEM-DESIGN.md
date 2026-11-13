# System design

OrderFit already follows the core ideas of the reference design (Cerebloom): AI proposes but
never writes, a deterministic engine owns every figure, a durable Postgres-backed worker runs
background jobs, writes are idempotent, and AI runs in explicit off/recorded/live modes. The
mobile work adds a client and a telco channel. It does not restructure the backend.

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
| API ↔ Applink | Only `orderfit/applink/client.py` calls Applink; credentials only in backend env | Code review, QA-05 |
| Engine / AI ↔ Applink | `engine/` and `agent/` never import `orderfit.applink` | `tests/test_applink_scaffold.py` |
| Engine ↔ everything | Only `agent/nodes/compute.py` calls the engine | `tests/test_architecture.py` |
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

System Design writes the same table for OTP linking, SMS alerts and the USSD menu (SD-03).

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
