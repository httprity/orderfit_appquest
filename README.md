<div align="center">

# OrderFit

**An evidence-first mobile decision system for small businesses**

[![Platform](https://img.shields.io/badge/platform-iOS%20%7C%20Android-7c3aed)](mobile/README.md)
[![Backend](https://img.shields.io/badge/backend-FastAPI%20%7C%20PostgreSQL-2563eb)](backend/README.md)
[![Expo](https://img.shields.io/badge/Expo-SDK%2058-111827)](mobile/package.json)
[![AppQuest](https://img.shields.io/badge/AppQuest-2.0-006b53)](docs/appquest/README.md)

[Documentation](docs/README.md) · [System design](docs/appquest/SYSTEM-DESIGN.md) ·
[Mobile API](docs/appquest/MOBILE-API.md) · [Getting started](#local-quick-start)

</div>

> **Purpose:** know whether accepting a customer order will break the business cash reserve,
> compare revised terms, and record a human-approved sandbox decision. AI proposes facts and
> language; the deterministic engine owns every number; a person confirms and approves.

## Table of contents

- [What OrderFit does](#what-orderfit-does)
- [How an assessment works](#how-an-assessment-works)
- [System architecture](#system-architecture)
- [Banglalink Applink flow](#banglalink-applink-flow)
- [Repository map](#repository-map)
- [Features and boundaries](#features-and-boundaries)
- [Local quick start](#local-quick-start)
- [Development checks](#development-checks)
- [Documentation](#documentation)
- [Team](#team)

## What OrderFit does

A profitable order can still create a cash shortfall before the customer pays. OrderFit
compares a dated opening-cash position, baseline obligations, receipts and reserve against
an order, then shows which exact terms improve the result.

- **Initial assessment:** confirm the business records, order inputs and policy.
- **Cash timeline:** inspect every day in the evaluation horizon, not only the final balance.
- **What-if previews:** isolate customer, supplier, cost and financing changes.
- **Counter-terms:** rank a deposit, supplier extension or financing plan from engine figures.
- **Human review:** snapshot the confirmed inputs before evaluation or approval.
- **Sandbox actions:** prepare, review and execute exact drafts without real commercial delivery.
- **Audit evidence:** retain revisions, approval bundles and operation outcomes.

| Component | Technology | Responsibility |
|---|---|---|
| Mobile | Expo SDK 58, React Native 0.88, Expo Router, TypeScript | iOS and Android client |
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy Core | Contracts, authorization, workflows and persistence |
| Database | PostgreSQL 17, Alembic, restricted roles, RLS | Durable tenant and financial evidence |
| Engine | Integer minor units and exact rounding | Daily cash, reserve, ranking and stress calculations |
| AI | Template, recorded, mock or live provider layer | Bounded extraction, explanation and what-if proposals |
| Telco | Banglalink Applink | OTP, Subscription, CaaS, SMS, USSD and callbacks |
| Local operations | Docker Compose | Expo, API and PostgreSQL together |
| Hosted operations | Render and PostgreSQL deployment runbooks | Public API and database setup |

## How an assessment works

```mermaid
flowchart TD
    A[Business signs in] --> B[Select authorized business]
    B --> C[Enter or import dated cash inputs]
    C --> D[Create saved order and attach evidence]
    D --> E[Review missing, conflicting or stale values]
    E --> F[Confirm snapshot and request evaluation]
    F --> G[Deterministic engine computes cash timeline]
    G --> H{Evaluation result}
    H -->|Safe| I[Display result and terms]
    H -->|Unsafe| J[Rank deposit, supplier and financing plans]
    H -->|Needs input| K[Display exact review actions]
    I --> L[Prepare exact sandbox bundle]
    J --> L
    L --> M[Password step-up and human approval]
    M --> N[Durable sandbox execution]
    N --> O[Audit trail and export]
```

A technical failure is not a financial rejection. Missing evaluations, stale inputs,
partial operations and provider failures remain visible and recoverable; they are never
replaced with a demo or synthetic verdict.

## System architecture

```mermaid
flowchart LR
    subgraph Client[React Native client]
        Router[Expo Router]
        Query[TanStack Query]
        Store[SecureStore]
    end

    subgraph Service[Mobile API and domain services]
        API[FastAPI]
        Auth[Bearer auth and RBAC]
        Workflows[Order and approval workflows]
        Engine[Deterministic engine]
        Agent[Guarded AI agent]
        Applink[Server-side Applink adapter]
    end

    subgraph Data[Persistence and external boundaries]
        PG[(PostgreSQL with RLS)]
        Jobs[Durable jobs]
        Provider[Optional AI provider]
        Carrier[Banglalink Applink]
    end

    Router --> Query --> API
    Store -. bearer session .-> Auth
    Auth --> API
    API --> Workflows
    Workflows --> Engine
    Workflows --> Agent
    Workflows --> Applink
    Workflows --> PG
    Workflows --> Jobs
    Agent -. typed proposals only .-> Provider
    Applink --> Carrier
    Carrier -- callbacks --> API
```

```mermaid
sequenceDiagram
    participant Person as Authorized person
    participant App as Expo app
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Engine as Financial engine

    Person->>App: Review and confirm order inputs
    App->>API: Bearer request with idempotency key
    API->>DB: Store revision and confirmation snapshot
    API->>Engine: Compute from the confirmed snapshot
    Engine-->>API: Exact result, timeline and flags
    API->>DB: Persist evaluation and operation evidence
    API-->>App: Return persisted result
    Person->>App: Prepare or approve an exact bundle
    App->>API: Reauthenticate and submit approval
    API->>DB: Validate freshness and record immutable approval
```

The browser and mobile app do not calculate or derive authoritative financial figures.
The API calls the shared engine and stores the result exactly as produced.

## Banglalink Applink flow

```mermaid
sequenceDiagram
    participant Owner
    participant App
    participant API
    participant Provider as Banglalink Applink

    Owner->>App: Request subscription or OTP action
    App->>API: Bearer-authenticated API request
    API->>Provider: Server-side, credentialed provider call
    Provider-->>API: Status response
    Provider-->>API: Authenticated callback
    API->>API: Verify token and DNS policy
    API->>API: Deduplicate and persist durable event
    API-->>App: Recorded outcome
```

| Applink API | OrderFit use |
|---|---|
| OTP | Link a Banglalink number to an OrderFit subscription |
| Subscription | Activate or cancel a monthly OrderFit Pro plan |
| CaaS | A separate one-off charge, confirmed by OTP |
| SMS | Reserve, evaluation and approval alerts; STATUS and STOP handling |
| USSD | Feature-phone access to the latest verdict, cash today and plan state |

The app never receives provider credentials or handles Applink `referenceNo`,
`requestCorrelator` or `subscriberId`. OTP is account-linking evidence, not sign-in.
Provider details and boundaries are in [APPLINK-INTEGRATION.md](docs/appquest/APPLINK-INTEGRATION.md).

## Repository map

```mermaid
flowchart TD
    Root[OrderFit]
    Root --> Mobile[mobile/<br/>Expo app]
    Root --> Backend[backend/<br/>API, engine, Applink, migrations]
    Root --> Docs[docs/<br/>contracts and architecture]
    Root --> Scripts[scripts/<br/>demo data tools]
    Root --> Render[render.yaml<br/>hosted API]
    Docs --> AppQuest[docs/appquest/<br/>AppQuest work]
    Docs --> Archive[docs/archive/<br/>dated evidence]
```

| Path | Purpose |
|---|---|
| [`mobile/`](mobile/) | Expo app, routes, components, API hooks, SecureStore and mock/live data |
| [`backend/`](backend/) | FastAPI, SQLAlchemy, Alembic, engine, AI and Applink adapters |
| [`docs/appquest/`](docs/appquest/) | Requirements, system design and integration contracts |
| [`docs/architecture/orderfit/`](docs/architecture/orderfit/) | Financial semantics, requirements, architecture and ADRs |
| [`docs/contracts/`](docs/contracts/) | HTTP, workflow, security and integration contracts |
| [`docs/database/`](docs/database/) | Database design and audit records |
| [`docs/deployment/`](docs/deployment/) | Local, Render and PostgreSQL hosting guidance |
| [`docs/archive/`](docs/archive/) | Dated reports and superseded handoffs retained for provenance |
| [`scripts/`](scripts/) | Synthetic demo data and seeding tools |

## Features and boundaries

| Capability | Current boundary |
|---|---|
| Dated cash baseline | Opening balance and cash events are persisted and revisable |
| Daily reserve simulation | The engine owns calculations and exact minor units |
| Counter-terms | Exact plans are engine-backed and ranked on the server |
| What-if previews | Separate hypothetical runs; confirmed inputs are not silently changed |
| Stale-input protection | Snapshot, revision and approval freshness are checked before commands |
| Payment and cheque records | APIs and engine services cover receipts, cheques and dishonour state |
| Password step-up | Separate approval bundles require the appropriate authorized role |
| Sandbox effects | Messages and commercial actions remain simulated |
| Tenant isolation | Membership, RBAC and PostgreSQL RLS are required system boundaries |
| Applink | Server-side callbacks and adapters; no real external commercial effect |

A path or feature name is not proof of hosted, native-device or provider acceptance.
Verify each feature in the target environment before relying on it.

## Local quick start

### 1. Create environment files

```sh
cp backend/.env.example backend/.env
cp mobile/.env.example mobile/.env.local
```

Generate distinct random password values for `backend/.env`:

```sh
python -c "import secrets; print(secrets.token_hex(24))"
```

Use the [backend setup guide](backend/README.md) for the exact variable names and role
separation. Never put credentials in `EXPO_PUBLIC_*` values.

### 2. Start the stack

```sh
docker compose --env-file backend/.env -f backend/compose.yaml up -d --build --wait
```

| Service | Default local URL |
|---|---|
| Mobile API | `http://127.0.0.1:8001` |
| OpenAPI | `http://127.0.0.1:8001/docs` |
| Expo Metro | `http://127.0.0.1:8081` |
| PostgreSQL | Internal Compose network only; no host port by default |

### 3. Provision synthetic demo data

```sh
docker compose --env-file backend/.env -f backend/compose.yaml run --rm migrate python -m orderfit_mobile.provision_demo owner@example.com "Demo business"
```

The command prompts for a password and creates data only in the dedicated local database.

### 4. Run in mock mode without the API

```sh
cd mobile
cp .env.example .env.local
npm ci
npm start
```

Set `EXPO_PUBLIC_DATA_MODE=mock` for the synthetic preview. Set `live` only after the
mobile API is running and `EXPO_PUBLIC_API_URL` points to it.

### 5. Stop the stack

```sh
docker compose --env-file backend/.env -f backend/compose.yaml down
```

Add `-v` only when intentionally deleting the disposable local database volume.

## Development checks

| Area | Commands |
|---|---|
| Backend dependencies | `cd backend && uv sync --locked` |
| Backend lint | `cd backend && uv run --locked ruff check .` |
| Backend tests | `cd backend && uv run --locked pytest -q` |
| Disposable PostgreSQL tests | Set `ORDERFIT_MOBILE_TEST_DOCKER=1` in the backend test environment |
| Mobile dependencies | `cd mobile && npm ci` |
| Mobile lint | `cd mobile && npm run lint` |
| Mobile types | `cd mobile && npm run typecheck` |
| Expo compatibility | `cd mobile && npx expo-doctor && npx expo install --check` |
| Native bundle export | `cd mobile && npx expo export --platform all` |
| Reference engine | `python docs/architecture/orderfit/fixtures/reference_engine.py --check` |
| Fixture self-test | `python docs/architecture/orderfit/fixtures/selftest.py` |

See [Development](docs/development.md) for complete setup and acceptance guidance.

## Safety and authority

- **Financial authority:** the engine owns calculations; AI and UI cannot derive verdicts.
- **Human authority:** confirmed snapshots and exact bundles require authorized review and step-up approval.
- **Tenant authority:** membership, role and row-level security are enforced independently of navigation.
- **Execution boundary:** order effects remain sandbox-only.
- **Secret boundary:** provider credentials remain server-side and never enter `EXPO_PUBLIC_*`.
- **Evidence boundary:** passing local checks do not establish hosted, device or carrier acceptance.
- **Recovery boundary:** lost responses recover the same operation identity and durable state.

## Documentation

| Document | Use it for |
|---|---|
| [Documentation index](docs/README.md) | Maintained guide directory |
| [AppQuest overview](docs/appquest/README.md) | Requirements and prior-work declaration |
| [System design](docs/appquest/SYSTEM-DESIGN.md) | Runtime, authority and operational boundaries |
| [Mobile API contract](docs/appquest/MOBILE-API.md) | App-facing HTTP and response contracts |
| [Integration guide](docs/appquest/INTEGRATION-GUIDE.md) | Engine and AI integration handover |
| [Applink integration](docs/appquest/APPLINK-INTEGRATION.md) | Provider APIs and callback rules |
| [Deployment runbook](docs/appquest/DEPLOYMENT-RUNBOOK.md) | Hosted deployment and recovery checklist |
| [Development guide](docs/development.md) | Local setup and executable checks |
| [Security model](docs/security/README.md) | Enforced boundaries and release limitations |
| [Database design](docs/database/database.md) | Schema and historical/current database guidance |
| [Documentation archive](docs/archive/README.md) | Dated release evidence and superseded plans |

## Team

| Member | Responsibility |
|---|---|
| **Tayeb** | Mobile frontend and Expo |
| **Pantha** | Backend, database and migrations |
| **Samprity** | Financial engine and bounded AI |
| **Sazid** | Applink, deployment, testing and security |

## Acceptance status

Local mock, unit and integration passes do not establish provider, native-device or
production acceptance by themselves. See [Development](docs/development.md), the
[deployment runbook](docs/appquest/DEPLOYMENT-RUNBOOK.md), and the
[AppQuest overview](docs/appquest/README.md).

## Prior work

OrderFit's original engine, web application, AI boundary and architecture were developed
before AppQuest 2.0 and are retained as prior work. See the
[prior-work declaration](docs/appquest/README.md#prior-work-declaration-must-go-in-the-submission).

## Safety

Order actions remain sandbox-only. The only real-money flows described by the current
AppQuest plan are Applink subscription and CaaS charges, both disclosed and authorized with
carrier-specific evidence. Applink credentials live only on the backend.
