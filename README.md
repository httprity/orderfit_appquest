<div align="center">

# OrderFit

**An evidence-first mobile decision system for small businesses**

[![Platform](https://img.shields.io/badge/platform-iOS%20%7C%20Android-7c3aed)](mobile/README.md)
[![Backend](https://img.shields.io/badge/backend-FastAPI%20%7C%20PostgreSQL-2563eb)](backend/README.md)
[![Expo](https://img.shields.io/badge/Expo-SDK%2058-111827)](mobile/package.json)
[![AppQuest](https://img.shields.io/badge/AppQuest-2.0-006b53)](docs/appquest/README.md)

[Documentation](docs/README.md) · [System design](docs/appquest/SYSTEM-DESIGN.md) ·
[Mobile API](docs/appquest/MOBILE-API.md) · [Task tracker](TASKS.html)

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
- [Team and task progress](#team-and-task-progress)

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
    Root --> Scripts[scripts/<br/>task and progress tools]
    Root --> Render[render.yaml<br/>hosted API]
    Root --> Team[TEAM_ASSIGNMENT.md<br/>roles and workflow]
    Docs --> AppQuest[docs/appquest/<br/>AppQuest work]
    Docs --> Archive[docs/archive/<br/>dated evidence]
```

| Path | Purpose |
|---|---|
| [`mobile/`](mobile/) | Expo app, routes, components, API hooks, SecureStore and mock/live data |
| [`backend/`](backend/) | FastAPI, SQLAlchemy, Alembic, engine, AI and Applink adapters |
| [`docs/appquest/`](docs/appquest/) | Requirements, roles, tasks, system design and integration contracts |
| [`docs/architecture/orderfit/`](docs/architecture/orderfit/) | Financial semantics, requirements, architecture and ADRs |
| [`docs/contracts/`](docs/contracts/) | HTTP, workflow, security and integration contracts |
| [`docs/database/`](docs/database/) | Database design and audit records |
| [`docs/deployment/`](docs/deployment/) | Local, Render and PostgreSQL hosting guidance |
| [`docs/archive/`](docs/archive/) | Dated reports and superseded handoffs retained for provenance |
| [`TASKS.html`](TASKS.html) | Generated task tracker |
| [`TEAM_ASSIGNMENT.md`](TEAM_ASSIGNMENT.md) | Team ownership, dependencies and Definition of Done |
| [`scripts/`](scripts/) | Task tracker, progress generation and repository consistency checks |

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
Recorded task evidence is authoritative for implementation status.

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
| Task tracker | `python scripts/tasks.py check` |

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
| [AppQuest overview](docs/appquest/README.md) | Requirements, roles and recorded tasks |
| [System design](docs/appquest/SYSTEM-DESIGN.md) | Runtime, authority and operational boundaries |
| [Mobile API contract](docs/appquest/MOBILE-API.md) | App-facing HTTP and response contracts |
| [Integration guide](docs/appquest/INTEGRATION-GUIDE.md) | Engine and AI integration handover |
| [Applink integration](docs/appquest/APPLINK-INTEGRATION.md) | Provider APIs and callback rules |
| [Deployment runbook](docs/appquest/DEPLOYMENT-RUNBOOK.md) | Hosted deployment and recovery checklist |
| [Development guide](docs/development.md) | Local setup and executable checks |
| [Security model](docs/security/README.md) | Enforced boundaries and release limitations |
| [Database design](docs/database/database.md) | Schema and historical/current database guidance |
| [Documentation archive](docs/archive/README.md) | Dated release evidence and superseded plans |

## Team and task progress

| Member | Responsibility |
|---|---|
| **Tayeb** | Mobile frontend and Expo |
| **Pantha** | Backend, database and migrations |
| **Samprity** | Financial engine and bounded AI |
| **Sazid** | Applink, deployment, testing and security |

Roles, ownership and the Definition of Done are in [TEAM_ASSIGNMENT.md](TEAM_ASSIGNMENT.md).
Task status and evidence live in [`docs/appquest/tasks.json`](docs/appquest/tasks.json) and
are rendered to [TASKS.html](TASKS.html).

## Team progress

<!-- TEAM_PROGRESS_START -->
<!-- Generated by scripts/update_progress.py from docs/appquest/tasks.json. Do not edit by hand. -->

**Overall completion: 52%** `█████░░░░░` (92 of 176 weighted points, 29 of 55 tasks done; last recorded change 2026-12-04)

| Team member | Responsibility | Done | In progress | Review | Blocked | To do | Completion |
|---|---|---:|---:|---:|---:|---:|---:|
| Tayeb | Mobile Frontend | 5 | 1 | 5 | 0 | 1 | **37%** `████░░░░░░` |
| Pantha | Backend & Database | 6 | 1 | 2 | 0 | 0 | **63%** `██████░░░░` |
| Samprity | Financial Engine & AI | 10 | 2 | 0 | 0 | 1 | **80%** `████████░░` |
| Sazid | DevOps, Testing & Applink | 8 | 6 | 2 | 1 | 4 | **40%** `████░░░░░░` |

Completion is weighted: done weight ÷ total weight of the member's tasks. Only `done` counts, and every done task cites evidence in [`tasks.json`](docs/appquest/tasks.json). Open [TASKS.html](TASKS.html) for done-when criteria, dependencies and evidence.

#### Blocked (1)

| Task | Owner | Priority | Weight | Title | Blocked by |
|---|---|---|---:|---|---|
| [BE-08](TASKS.html#BE-08) | Sazid | P2 | 3 | USSD menu (session store, mt-cont / mt-fin) | Shared Banglalink USSD shortcode 213 rejected all tested 3-digit keywords (000-999) on portal; backend USSD menu implemented behind APPLINK_USSD_SEND_URL pending Banglalink NOC manual subcode assignment |

#### In progress and in review (19)

| Task | Owner | Status | Priority | Title | Waiting on |
|---|---|---|---|---|---|
| [BE-01](TASKS.html#BE-01) | Pantha | In progress | P0 | Mobile auth: token sign-in and Bearer writes | - |
| [SD-04](TASKS.html#SD-04) | Sazid | In progress | P0 | Applink SP account, application and both approval emails; public HTTPS backend with static IP | - |
| [EN-08](TASKS.html#EN-08) | Samprity | In progress | P0 | Financial result schema for the app (risk level, cash timeline, reserve shortfall, counter-terms) | - |
| [OPS-01](TASKS.html#OPS-01) | Sazid | In progress | P0 | Deploy backend and PostgreSQL behind public HTTPS with a static egress IP | - |
| [OPS-02](TASKS.html#OPS-02) | Sazid | In progress | P0 | Environment and secret management (Applink credentials server-side only) | OPS-01 |
| [BE-05](TASKS.html#BE-05) | Sazid | In progress | P0 | Subscription + OTP: consent record, /applink/subscription routes, local mirror | BE-01, SD-02, SD-04 |
| [QA-03](TASKS.html#QA-03) | Sazid | In progress | P1 | Mobile checks and a device test checklist (Android + iOS) | - |
| [BE-07](TASKS.html#BE-07) | Sazid | In progress | P1 | SMS alerts and MO keywords (STATUS, STOP/UNSUB) | BE-05 |
| [BE-09](TASKS.html#BE-09) | Samprity | In progress | P1 | AI live mode for the demo (what-if from the app) | BE-01 |
| [FE-11](TASKS.html#FE-11) | Tayeb | In progress | P2 | Payment and cheque tracking screens (receivables, cheque status, dishonour flag) | - |
| [FE-02](TASKS.html#FE-02) | Tayeb | In review | P0 | Sign-in and sign-up screens with real error states | - |
| [SD-02](TASKS.html#SD-02) | Sazid | In review | P0 | Freeze the app-facing Applink contract | SD-01 |
| [BE-02](TASKS.html#BE-02) | Pantha | In review | P0 | Password step-up and bundle approval with Bearer sessions | BE-01 |
| [FE-05](TASKS.html#FE-05) | Tayeb | In review | P0 | Orders: list, manual new-order form, detail (review, confirm, evaluate) | BE-01 |
| [FE-08](TASKS.html#FE-08) | Tayeb | In review | P0 | Evaluation chart and negotiation (what-if, bundle, step-up, sandbox execute) | FE-05, BE-02 |
| [FE-06](TASKS.html#FE-06) | Tayeb | In review | P1 | Cash tab: baseline, cash events, reserve constraints | BE-01 |
| [SD-03](TASKS.html#SD-03) | Pantha | In review | P1 | Architecture diagram and proposal pages P5 (technical) and P6 (Applink APIs and flows) | SD-02 |
| [QA-05](TASKS.html#QA-05) | Sazid | In review | P1 | Security review of the Applink and mobile paths | BE-05 |
| [FE-10](TASKS.html#FE-10) | Tayeb | In review | P2 | Bengali strings for core screens | - |

<details>
<summary><strong>Pending (6)</strong></summary>

| Task | Owner | Priority | Weight | Title | Waiting on |
|---|---|---|---:|---|---|
| [SD-01](TASKS.html#SD-01) | Sazid | P0 | 2 | Confirm the Applink API-to-feature mapping and prices | - |
| [FE-12](TASKS.html#FE-12) | Tayeb | P0 | 5 | Live mode against the deployed backend: loading, error and offline states | BE-01, OPS-01 |
| [QA-04](TASKS.html#QA-04) | Sazid | P0 | 3 | Limited Production run with whitelisted test numbers | BE-05, SD-04 |
| [QA-06](TASKS.html#QA-06) | Sazid | P0 | 3 | Record the 2-minute English demo video showing Applink working | QA-04, FE-08 |
| [SD-06](TASKS.html#SD-06) | Sazid | P0 | 3 | Prior-work, open-source and AI-tool disclosure; assemble and submit the proposal PDF | SD-03, SD-05, QA-06 |
| [SD-05](TASKS.html#SD-05) | Samprity | P1 | 3 | Revenue model, 6-month plan, promotion (P7) and Blank Page (P8) | SD-01 |

</details>

<details>
<summary><strong>Completed (29)</strong></summary>

| Task | Owner | Priority | Weight | Title |
|---|---|---|---:|---|
| [EN-01](TASKS.html#EN-01) | Samprity | P0 | 3 | Prior work (declared in the submission): engine-0.2.1 preserved: reference fixtures, independent and edge tests |
| [EN-02](TASKS.html#EN-02) | Samprity | P0 | 2 | Prior work (declared in the submission): Integer minor units and exact half-up basis-point rounding |
| [EN-03](TASKS.html#EN-03) | Samprity | P0 | 5 | Prior work (declared in the submission): Daily cash simulation, per-day reserve check, baseline vs order comparison and verdict |
| [EN-04](TASKS.html#EN-04) | Samprity | P0 | 5 | Prior work (declared in the submission): Minimum advance payment and counter-term options (deposit, supplier extension, financing) with ranking |
| [BE-11](TASKS.html#BE-11) | Pantha | P0 | 2 | Mobile API contract: OrderFit endpoints used by mobile/src/lib/api/orderfit.ts |
| [BE-03](TASKS.html#BE-03) | Sazid | P0 | 5 | Implement ApplinkClient (backend/orderfit_mobile/applink/client.py) |
| [BE-04](TASKS.html#BE-04) | Sazid | P0 | 3 | Mount Applink callbacks as durable worker jobs |
| [QA-02](TASKS.html#QA-02) | Sazid | P0 | 3 | Backend Applink tests against the mock server |
| [BE-15](TASKS.html#BE-15) | Pantha | P0 | 3 | Scaffold a standalone mobile API and PostgreSQL database |
| [FE-09](TASKS.html#FE-09) | Tayeb | P0 | 3 | Plan screens: subscription state, link number (OTP), unsubscribe, one-off CaaS payment |
| [AI-01](TASKS.html#AI-01) | Samprity | P1 | 3 | Prior work (declared in the submission): Structured document and purchase-order extraction (off / recorded modes) with guards |
| [AI-02](TASKS.html#AI-02) | Samprity | P1 | 2 | Prior work (declared in the submission): AI explanations and negotiation wording with number and terms guards |
| [BE-12](TASKS.html#BE-12) | Pantha | P1 | 3 | Prior work (declared in the submission): FastAPI API, PostgreSQL schema and migrations, customers, payees, cash events, deals |
| [BE-13](TASKS.html#BE-13) | Pantha | P1 | 3 | Prior work (declared in the submission): Authentication, RBAC (owner, risk, commercial, auditor, viewer) and RLS tenant isolation |
| [BE-14](TASKS.html#BE-14) | Pantha | P1 | 3 | Prior work (declared in the submission): Owner approval workflow, password step-up, sandbox execution and audit trail |
| [EN-05](TASKS.html#EN-05) | Samprity | P1 | 3 | Prior work (declared in the submission): Stress scenarios: customer payment delay, partial payment (haircut), receivable delay, cost increase |
| [SD-00](TASKS.html#SD-00) | Samprity | P1 | 3 | Project scaffold: Expo app, Applink stubs, role docs, task tracker |
| [FE-01](TASKS.html#FE-01) | Tayeb | P1 | 3 | Design tokens and shared components (buttons, inputs, cards, status pills, money display) |
| [QA-01](TASKS.html#QA-01) | Sazid | P1 | 2 | Test plan mapped to the booklet checklist and scoring |
| [FE-03](TASKS.html#FE-03) | Tayeb | P1 | 3 | React Query hooks per endpoint with the mock/live switch |
| [FE-04](TASKS.html#FE-04) | Tayeb | P1 | 3 | Overview tab |
| [BE-06](TASKS.html#BE-06) | Sazid | P1 | 5 | CaaS charge ledger and /applink/charges routes |
| [OPS-03](TASKS.html#OPS-03) | Sazid | P1 | 3 | CI pipeline: mobile lint/typecheck, backend ruff/pytest, tasks check |
| [QA-07](TASKS.html#QA-07) | Sazid | P1 | 3 | Regression: RBAC, tenant isolation, approval and financial DB suites on disposable PostgreSQL |
| [BE-10](TASKS.html#BE-10) | Pantha | P2 | 5 | Payment and cheque management APIs (record receipts, cheque status, dishonour) |
| [EN-06](TASKS.html#EN-06) | Samprity | P2 | 3 | Order cancellation scenario |
| [EN-07](TASKS.html#EN-07) | Samprity | P2 | 3 | Cheque-dishonour scenario |
| [FE-07](TASKS.html#FE-07) | Tayeb | P2 | 3 | More: customers, payees, financing offers, audit trail, team, settings |
| [OPS-04](TASKS.html#OPS-04) | Sazid | P2 | 2 | Deployment and runbook documentation for the AppQuest backend |

</details>

<!-- TEAM_PROGRESS_END -->

### Updating progress

Progress is recorded, not detected: a task is done only when its owner marks it done with
actual evidence. Each command updates `docs/appquest/tasks.json` and regenerates `TASKS.html`
and the README progress section.

```sh
python scripts/tasks.py mine "Sazid"
python scripts/tasks.py start FE-02
python scripts/tasks.py done FE-02 --evidence "test name, screenshot or PR link"
python scripts/tasks.py block BE-05 --note "waiting for Applink approval"
python scripts/tasks.py check
```

## Acceptance status

The task registry distinguishes implementation, review, hosted and device gates. Local
mock, unit and integration passes do not establish provider, native-device or production
acceptance by themselves. See [Development](docs/development.md), the
[deployment runbook](docs/appquest/DEPLOYMENT-RUNBOOK.md), and the
[AppQuest overview](docs/appquest/README.md).

## Prior work

OrderFit's original engine, web application, AI boundary and architecture were developed
before AppQuest 20 and are retained as prior work. AppQuest-specific work is tracked in
[`docs/appquest/tasks.json`](docs/appquest/tasks.json). Tasks named "Prior work" verify
existing code rather than represent new implementation.

## Safety

Order actions remain sandbox-only. The only real-money flows described by the current
AppQuest plan are Applink subscription and CaaS charges, both disclosed and authorized with
carrier-specific evidence. Applink credentials live only on the backend.
