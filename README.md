<div align="center">

# OrderFit Mobile

**Know whether an order fits your cash, before you accept it. On iOS and Android, with Banglalink Applink.**

AppQuest 2.0 · Team: Tayeb (Mobile Frontend), Pantha (Backend & Database), Samprity (Financial Engine & AI), Sazid (DevOps, Testing & Applink)

[Team assignment](TEAM_ASSIGNMENT.md) · [Task tracker](TASKS.html) · [AppQuest docs](docs/appquest/README.md) · [Mobile app](mobile/README.md)

</div>

> **Team:** open [`TEAM_ASSIGNMENT.md`](TEAM_ASSIGNMENT.md) for roles and workflow and
> [`TASKS.html`](TASKS.html) for your tasks, or run `python scripts/tasks.py mine <your name>`.

## The problem

A small business gets a large customer order. A profitable order can still leave it short of
cash before the customer pays: materials, wages and freight go out weeks before the receipt
comes in, and one late payment or bounced cheque can push the business below the cash it must
keep on hand. Owners usually check this in a notebook or spreadsheet, slowly and without
testing what happens if the customer pays late.

## The idea

OrderFit's deterministic engine compares the dated cash baseline
with the order and shows whether accepting it as offered breaks the safe cash reserve on any
day, and which change makes it safe: a customer deposit, longer supplier terms, or financing.
AI only proposes extracted facts and wording; it never calculates or approves. A person
confirms inputs and approves every action. Actions run in a sandbox and land in an audit trail.

**Value:** the owner sees in seconds whether to accept, counter or decline, with the exact
counter-terms and the figures behind them, before committing to the customer.

For AppQuest 2.0 the OrderFit web app becomes a React Native app, connected to Applink:

| Applink API | Use in OrderFit |
|---|---|
| OTP | Link the owner's Banglalink number; activates the subscription |
| Subscription | Monthly OrderFit Pro plan |
| CaaS | One-off paid actions, confirmed by OTP |
| SMS | Reserve-breach and approval alerts; STATUS / STOP keywords |
| USSD | Feature-phone menu: latest order verdict, cash today, plan |

Details and rules: [docs/appquest/APPLINK-INTEGRATION.md](docs/appquest/APPLINK-INTEGRATION.md).

## Product features and prior work

| Feature | Where |
|---|---|
| Daily cash simulation with a per-day reserve check, baseline vs order | `backend/orderfit_mobile/engine/` (engine-0.3.0), ported from the prior-work `backend_legacy/orderfit/engine/` (engine-0.2.1) |
| Counter-terms: minimum advance, supplier extension, financing, ranked | `backend/orderfit_mobile/engine/options.py`, `rank.py` |
| Stress scenarios: late payment, partial payment, cost increase | `backend/orderfit_mobile/engine/stress.py` |
| Cheque dishonour (EN-07): recorded or what-if, not cleared or reversed; recoveries, bank charges and losses reported separately | `backend/orderfit_mobile/engine/dishonour.py`. Engine only, not yet connected; see the [BE-10 handoff](docs/appquest/EN-07-BE10-HANDOFF.md) |
| AI extraction and wording, guarded; off / recorded / live modes | `backend_legacy/orderfit/agent/` |
| Roles, tenant isolation (PostgreSQL RLS), step-up approval, audit trail | `backend_legacy/orderfit/services/`, `backend_legacy/migrations/` |
| Mobile app: Overview, Orders, Cash, More, Plan; English and Bangla | `mobile/src/app/` |
| Applink: OTP, Subscription, CaaS, SMS, USSD | `backend_legacy/orderfit/applink/` (reference stubs) |

Status of each feature is in the progress section below; a listed path is not proof that it works end to end.

## Target mobile architecture

```mermaid
flowchart LR
    App[React Native app<br/>Expo, iOS + Android] -- HTTPS, Bearer token --> API[FastAPI API]
    API --> DB[(PostgreSQL + RLS)]
    Worker[Durable worker] --> DB
    Worker --> Engine[Deterministic engine]
    Worker --> LLM[AI proposals, llm.py]
    API --> AL[applink/ client + callbacks]
    AL -- JSON over HTTPS --> Applink[Applink / Banglalink]
    Phone[Any phone: SMS / USSD] <--> Applink
```

| Layer | Technology |
|---|---|
| Mobile | Expo SDK 58, React Native 0.88, Expo Router, TypeScript, TanStack Query, Expo SecureStore |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, psycopg 3, Alembic (manual SQL), uv |
| Data | Dedicated PostgreSQL 17. Tenant tables, row-level security and durable jobs are planned |
| AI | OpenAI Responses API behind `agent/llm.py`, off / recorded / live modes |
| Telco | Banglalink Applink (OTP, Subscription, CaaS, SMS, USSD) |
| Deploy | Local mobile Compose in `backend/compose.yaml`. Root Compose, Render and Azure configs target the legacy web backend |

Full design: [docs/appquest/SYSTEM-DESIGN.md](docs/appquest/SYSTEM-DESIGN.md).

## Repository

| Path | What |
|---|---|
| `mobile/` | React Native (Expo) app for iOS and Android: the AppQuest deliverable |
| `backend/` | [Standalone mobile API and PostgreSQL scaffold](backend/README.md), and the financial engine in `orderfit_mobile/engine/` |
| `backend_legacy/` | Original web API, worker, engine, AI boundary and database migrations |
| `web/` | Original Next.js web app: the reference the mobile screens are ported from |
| `docs/appquest/` | Requirements, roles, tasks (`tasks.json`), Applink integration, system design |
| `docs/` | Contracts, architecture, database and workflow docs the backend relies on |
| `TEAM_ASSIGNMENT.md` | Roles, responsibilities, dependencies, Definition of Done, Git workflow |
| `TASKS.html` | Team task tracker, generated by `scripts/tasks.py` |

## Team

| Member | Role | Owns |
|---|---|---|
| Tayeb | Mobile Frontend Lead | `mobile/` |
| Pantha | Backend & Database Lead | Mobile API, persistence and migrations in `backend/` |
| Samprity | Financial Engine & AI Lead | Mobile engine, AI and reference fixtures |
| Sazid | DevOps, Testing & Applink Lead | Mobile Applink integration, deployment, CI, tests and evidence |

Responsibilities, dependencies and the Definition of Done: [TEAM_ASSIGNMENT.md](TEAM_ASSIGNMENT.md).

## Team progress

<!-- TEAM_PROGRESS_START -->
<!-- Generated by scripts/update_progress.py from docs/appquest/tasks.json. Do not edit by hand. -->

**Overall completion: 41%** `████░░░░░░` (72 of 176 weighted points, 23 of 55 tasks done; last recorded change 2026-11-27)

| Team member | Responsibility | Done | In progress | Review | Blocked | To do | Completion |
|---|---|---:|---:|---:|---:|---:|---:|
| Tayeb | Mobile Frontend | 4 | 1 | 6 | 0 | 1 | **29%** `███░░░░░░░` |
| Pantha | Backend & Database | 6 | 1 | 2 | 0 | 0 | **63%** `██████░░░░` |
| Samprity | Financial Engine & AI | 8 | 2 | 0 | 0 | 3 | **65%** `██████░░░░` |
| Sazid | DevOps, Testing & Applink | 5 | 9 | 0 | 1 | 6 | **23%** `██░░░░░░░░` |

Completion is weighted: done weight ÷ total weight of the member's tasks. Only `done` counts, and every done task cites evidence in [`tasks.json`](docs/appquest/tasks.json). Open [TASKS.html](TASKS.html) for done-when criteria, dependencies and evidence.

#### Blocked (1)

| Task | Owner | Priority | Weight | Title | Blocked by |
|---|---|---|---:|---|---|
| [BE-08](TASKS.html#BE-08) | Sazid | P2 | 3 | USSD menu (session store, mt-cont / mt-fin) | Shared Banglalink USSD shortcode 213 rejected all tested 3-digit keywords (000-999) on portal; backend USSD menu implemented behind APPLINK_USSD_SEND_URL pending Banglalink NOC manual subcode assignment |

#### In progress and in review (21)

| Task | Owner | Status | Priority | Title | Waiting on |
|---|---|---|---|---|---|
| [BE-01](TASKS.html#BE-01) | Pantha | In progress | P0 | Mobile auth: token sign-in and Bearer writes | - |
| [SD-04](TASKS.html#SD-04) | Sazid | In progress | P0 | Applink SP account, application and both approval emails; public HTTPS backend with static IP | - |
| [EN-08](TASKS.html#EN-08) | Samprity | In progress | P0 | Financial result schema for the app (risk level, cash timeline, reserve shortfall, counter-terms) | - |
| [OPS-01](TASKS.html#OPS-01) | Sazid | In progress | P0 | Deploy backend and PostgreSQL behind public HTTPS with a static egress IP | - |
| [BE-04](TASKS.html#BE-04) | Sazid | In progress | P0 | Mount Applink callbacks as durable worker jobs | - |
| [OPS-02](TASKS.html#OPS-02) | Sazid | In progress | P0 | Environment and secret management (Applink credentials server-side only) | OPS-01 |
| [BE-05](TASKS.html#BE-05) | Sazid | In progress | P0 | Subscription + OTP: consent record, /applink/subscription routes, local mirror | BE-01, BE-04, SD-02, SD-04 |
| [QA-03](TASKS.html#QA-03) | Sazid | In progress | P1 | Mobile checks and a device test checklist (Android + iOS) | - |
| [BE-06](TASKS.html#BE-06) | Sazid | In progress | P1 | CaaS charge ledger and /applink/charges routes | BE-04, SD-02 |
| [OPS-03](TASKS.html#OPS-03) | Sazid | In progress | P1 | CI pipeline: mobile lint/typecheck, backend ruff/pytest, tasks check | - |
| [BE-07](TASKS.html#BE-07) | Sazid | In progress | P1 | SMS alerts and MO keywords (STATUS, STOP/UNSUB) | BE-05 |
| [EN-07](TASKS.html#EN-07) | Samprity | In progress | P2 | Cheque-dishonour scenario | - |
| [FE-11](TASKS.html#FE-11) | Tayeb | In progress | P2 | Payment and cheque tracking screens (receivables, cheque status, dishonour flag) | - |
| [FE-02](TASKS.html#FE-02) | Tayeb | In review | P0 | Sign-in and sign-up screens with real error states | - |
| [BE-02](TASKS.html#BE-02) | Pantha | In review | P0 | Password step-up and bundle approval with Bearer sessions | BE-01 |
| [FE-05](TASKS.html#FE-05) | Tayeb | In review | P0 | Orders: list, manual new-order form, detail (review, confirm, evaluate) | BE-01 |
| [FE-09](TASKS.html#FE-09) | Tayeb | In review | P0 | Plan screens: subscription state, link number (OTP), unsubscribe, one-off CaaS payment | SD-02 |
| [FE-08](TASKS.html#FE-08) | Tayeb | In review | P0 | Evaluation chart and negotiation (what-if, bundle, step-up, sandbox execute) | FE-05, BE-02 |
| [FE-06](TASKS.html#FE-06) | Tayeb | In review | P1 | Cash tab: baseline, cash events, reserve constraints | BE-01 |
| [SD-03](TASKS.html#SD-03) | Pantha | In review | P1 | Architecture diagram and proposal pages P5 (technical) and P6 (Applink APIs and flows) | SD-02 |
| [FE-10](TASKS.html#FE-10) | Tayeb | In review | P2 | Bengali strings for core screens | - |

<details>
<summary><strong>Pending (10)</strong></summary>

| Task | Owner | Priority | Weight | Title | Waiting on |
|---|---|---|---:|---|---|
| [SD-01](TASKS.html#SD-01) | Sazid | P0 | 2 | Confirm the Applink API-to-feature mapping and prices | - |
| [SD-02](TASKS.html#SD-02) | Sazid | P0 | 2 | Freeze the app-facing Applink contract | SD-01 |
| [FE-12](TASKS.html#FE-12) | Tayeb | P0 | 5 | Live mode against the deployed backend: loading, error and offline states | BE-01, OPS-01 |
| [QA-04](TASKS.html#QA-04) | Sazid | P0 | 3 | Limited Production run with whitelisted test numbers | BE-05, SD-04 |
| [QA-06](TASKS.html#QA-06) | Sazid | P0 | 3 | Record the 2-minute English demo video showing Applink working | QA-04, FE-08, FE-09 |
| [SD-06](TASKS.html#SD-06) | Sazid | P0 | 3 | Prior-work, open-source and AI-tool disclosure; assemble and submit the proposal PDF | SD-03, SD-05, QA-06 |
| [BE-09](TASKS.html#BE-09) | Samprity | P1 | 3 | AI live mode for the demo (what-if from the app) | BE-01 |
| [QA-05](TASKS.html#QA-05) | Sazid | P1 | 3 | Security review of the Applink and mobile paths | BE-05, BE-06 |
| [SD-05](TASKS.html#SD-05) | Samprity | P1 | 3 | Revenue model, 6-month plan, promotion (P7) and Blank Page (P8) | SD-01 |
| [EN-06](TASKS.html#EN-06) | Samprity | P2 | 3 | Order cancellation scenario | - |

</details>

<details>
<summary><strong>Completed (23)</strong></summary>

| Task | Owner | Priority | Weight | Title |
|---|---|---|---:|---|
| [EN-01](TASKS.html#EN-01) | Samprity | P0 | 3 | Prior work (declared in the submission): engine-0.2.1 preserved: reference fixtures, independent and edge tests |
| [EN-02](TASKS.html#EN-02) | Samprity | P0 | 2 | Prior work (declared in the submission): Integer minor units and exact half-up basis-point rounding |
| [EN-03](TASKS.html#EN-03) | Samprity | P0 | 5 | Prior work (declared in the submission): Daily cash simulation, per-day reserve check, baseline vs order comparison and verdict |
| [EN-04](TASKS.html#EN-04) | Samprity | P0 | 5 | Prior work (declared in the submission): Minimum advance payment and counter-term options (deposit, supplier extension, financing) with ranking |
| [BE-11](TASKS.html#BE-11) | Pantha | P0 | 2 | Mobile API contract: OrderFit endpoints used by mobile/src/lib/api/orderfit.ts |
| [BE-03](TASKS.html#BE-03) | Sazid | P0 | 5 | Implement ApplinkClient (backend/orderfit_mobile/applink/client.py) |
| [QA-02](TASKS.html#QA-02) | Sazid | P0 | 3 | Backend Applink tests against the mock server |
| [BE-15](TASKS.html#BE-15) | Pantha | P0 | 3 | Scaffold a standalone mobile API and PostgreSQL database |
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
| [QA-07](TASKS.html#QA-07) | Sazid | P1 | 3 | Regression: RBAC, tenant isolation, approval and financial DB suites on disposable PostgreSQL |
| [BE-10](TASKS.html#BE-10) | Pantha | P2 | 5 | Payment and cheque management APIs (record receipts, cheque status, dishonour) |
| [FE-07](TASKS.html#FE-07) | Tayeb | P2 | 3 | More: customers, payees, financing offers, audit trail, team, settings |
| [OPS-04](TASKS.html#OPS-04) | Sazid | P2 | 2 | Deployment and runbook documentation for the AppQuest backend |

</details>

<!-- TEAM_PROGRESS_END -->

### Updating progress

Progress is recorded, not detected: a task is done only when its owner marks it done with
evidence. Each command below updates `docs/appquest/tasks.json` and regenerates `TASKS.html`
and the section above. Commit all three with your work.

```sh
python scripts/tasks.py start FE-02
python scripts/tasks.py done FE-02 --evidence "test name, screenshot or PR link"
python scripts/tasks.py block BE-05 --note "waiting for Applink approval"
python scripts/update_progress.py        # only rewrite the README section
python scripts/tasks.py check            # exit 1 if TASKS.html or README is stale
```

A commit tag such as `[done FE-02]` also works; the `Team progress` workflow regenerates
`TASKS.html` and this section on every push to `main`. Weights and priorities live in
`tasks.json`; change them only by team agreement.

## Testing and deployment status

| Area | Status (2026-11-25, commit `a67093e`) |
|---|---|
| Mobile lint, typecheck, prototype checks | Pass (Node 22.14, Linux) |
| Backend ruff; DB-free pytest (`--ignore=tests/db --ignore=tests/stress`) | Pass; 586 passed, 1 skipped |
| Engine reference fixtures; AI guard self-test | Pass; 22 cases, 0 problems |
| Mobile backend and engine (`backend/`: `uv run --locked pytest -q`, `uv run --locked ruff check .`) | Pass; 159 passed, including 14 cheque-dishonour fixtures (2026-11-26, commit `ef11646`) |
| Ported engine vs legacy (`backend/tests/engine/check_legacy_equivalence.py`) | 26 of 26 results identical apart from the calculator version and a null `dishonours` field; input hashes unchanged (2026-11-26) |
| Cheque dishonour, end to end | Not done: engine only. BE-10, the confirmed-input contract and FE-11 screens are pending |
| Backend DB suites (`pytest -q tests/db`, disposable PostgreSQL via Docker) | Pass; 251 passed, 1 skipped |
| Android / iOS device run | Not run (QA-03) |
| Backend deployment for AppQuest | Live at https://orderfit-api.onrender.com (Render Free + Neon); `/health` 200, `/ready` 503 without worker; shared egress IPs only, see [docs/deployment/render.md](docs/deployment/render.md) (OPS-01 in progress) |
| Applink, any API end to end | Not done (BE-03, BE-05) |

## Quick start

### Run the mobile stack with Docker

Start Docker Desktop or a Docker Engine with Compose v2. Run these commands from
the repository root. On a new checkout, create the two local environment files:

```sh
cp backend/.env.example backend/.env
cp mobile/.env.example mobile/.env.local
```

In `backend/.env`, replace the three password placeholders with distinct
random URL-safe passwords. Generate each value with
`python -c "import secrets; print(secrets.token_hex(24))"` if Python is installed.
If you're reusing an existing PostgreSQL volume, keep its existing credentials.

```sh
# First start, or after changing source or dependencies
docker compose --env-file backend/.env -f backend/compose.yaml up -d --build --wait

# Subsequent starts using the existing images
docker compose --env-file backend/.env -f backend/compose.yaml up -d --wait

# Stop Expo, the API, and PostgreSQL while keeping database data
docker compose --env-file backend/.env -f backend/compose.yaml down
```

Open [Expo Web](http://127.0.0.1:8081) and [API docs](http://127.0.0.1:8001/docs).
The stack applies database migrations before the API starts. For a fresh local
database, create a demo account and sign in with the password you enter at the prompt:

```sh
docker compose --env-file backend/.env -f backend/compose.yaml run --rm migrate python -m orderfit_mobile.provision_demo owner@example.com "Demo business"
```

See the [mobile app guide](mobile/README.md#run) for Expo Go on a phone, emulator
addresses, or running Expo separately. The [legacy development guide](docs/development.md)
covers the original web stack.

### Run the mobile app with mock data

For an Expo preview without the API or database, set
`EXPO_PUBLIC_DATA_MODE=mock` in `mobile/.env.local` and run:

```sh
cd mobile
npm ci
npm start
```

## Checks

| Where | Commands |
|---|---|
| `mobile/` | `npm run lint`, `npm run typecheck` |
| `backend/` | `uv sync --locked`, `uv run --locked ruff check .`, `uv run --locked pytest -q` |
| repo root | `python scripts/tasks.py check` |

For checks on the original web API, see the [legacy verification commands](docs/development.md#verification).

## Prior work

OrderFit's backend, engine, AI boundary and web app were built before AppQuest 2.0 and are
declared as prior work: they arrive in this repository's first commit. Everything after that
commit is hackathon work. See [docs/appquest/README.md](docs/appquest/README.md). Tasks in the
tracker whose title starts with "Prior work" record verification of that code, not new work.

## Safety

Order actions (messages, commitments, payments to suppliers or lenders) are sandbox-only. The
only real money is the Applink subscription and CaaS charges, both disclosed and authorised by
the user with an OTP. Applink credentials live only on the backend.
