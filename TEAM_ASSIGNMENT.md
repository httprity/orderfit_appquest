# OrderFit Mobile: team assignment

AppQuest 2.0 (Banglalink Innovation Hackathon). This file says who owns what and how we work.
Task status, weights and evidence live only in [`docs/appquest/tasks.json`](docs/appquest/tasks.json);
[`TASKS.html`](TASKS.html) and the README's **Team progress** section are generated from it.

## Project

OrderFit tells a small business whether accepting a customer order as offered would push its
cash below a safe reserve on any day, and which change makes it safe: a customer deposit,
longer supplier terms or financing. A deterministic engine owns every figure, AI only proposes
facts and wording, a person approves every action, and order actions run in a sandbox. For
AppQuest the web app becomes an Expo app for iOS and Android, connected to Applink (OTP,
Subscription, CaaS, SMS, USSD).

## Objectives

1. Ship the mobile app in live mode against a deployed backend, with the full order journey.
2. Prove at least one Applink API end to end (required for prize eligibility); target OTP → Subscription.
3. Keep the engine, AI boundary, approvals and tenant isolation correct and tested.
4. Submit the 8-page proposal, GitHub link and a 2-minute English demo by **30 Nov 2026, 11:59 PM BST**.
5. If shortlisted: production-ready on live Applink APIs by **16 Dec 2026**.

## Roles

| Member | Role | Task IDs | Owns (directories) | Main deliverable |
|---|---|---|---|---|
| **Tayeb** | Mobile Frontend Lead | FE-01 … FE-12 | `mobile/` | Mobile app connected to the backend |
| **Pantha** | Backend & Database Lead | BE-01, BE-02, BE-10 … BE-14, SD-03 | `backend/orderfit_mobile/api/`, `services/`, `store/`, `workflow/`, `contracts/`, `backend/migrations/` | Secure, documented FastAPI backend |
| **Samprity** | Financial Engine & AI Lead | EN-01 … EN-08, AI-01, AI-02, BE-09, SD-00, SD-05 | `backend/orderfit_mobile/engine/`, `backend/orderfit_mobile/agent/`, `docs/architecture/orderfit/fixtures/` | Tested, explainable engine with bounded AI |
| **Sazid** | DevOps, Testing & Applink Lead | BE-03 … BE-08, SD-01, SD-02, SD-04, SD-06, OPS-01 … OPS-04, QA-01 … QA-07 | `backend/orderfit_mobile/applink/`, `render.yaml`, `deploy/`, `.github/`, `backend/tests/` (integration), `docs/appquest/evidence/` | Deployed, tested app with working Applink |

Task IDs are permanent. A prefix records where a task started (BE-03 … BE-08 began as backend
tasks and SD-xx as system-design tasks); the `owner` field in `tasks.json` is authoritative.

### Tayeb: Mobile Frontend

- Expo Router navigation, UI/UX, English and Bangla interface.
- Sign-in and sign-up, Overview dashboard, order creation and management.
- Cash-flow and scenario-result charts, owner approval, payment and cheque tracking screens.
- TanStack Query hooks, FastAPI integration, SecureStore tokens, loading/error/offline states.
- The app never does financial arithmetic and never calls Applink.

### Pantha: Backend & Database

- FastAPI routes, Pydantic v2 schemas, SQLAlchemy 2 mappings, manual SQL migrations.
- Authentication, RBAC, multi-tenant PostgreSQL RLS, users and businesses.
- Orders, customers (buyers), payees (suppliers), payments and cheques APIs.
- Calls the engine only through `agent/nodes/compute.py`; owner approval, password step-up, audit trail.
- Durable worker and webhook infrastructure that the Applink callbacks run on; API contracts for the app.

### Samprity: Financial Engine & AI

- Preserve engine-0.2.1: integer minor units, exact half-up basis-point rounding, daily simulation,
  per-day reserve check, baseline vs order, feasibility, minimum advance.
- Scenarios: payment delay, partial payment, cost increase (exist); cheque dishonour and order
  cancellation (to build); supplier rescheduling and counter-term optimisation.
- Financial result schema for the app: risk level, cash timeline, reserve shortfall, counter-terms.
- AI through `agent/llm.py` only: document and term extraction, explanations, negotiation wording.
- Rules: AI never calculates figures, changes confirmed inputs or approves commitments; the engine
  validates every option; `engine/` and `agent/` never import `orderfit.applink`
  (`tests/test_applink_scaffold.py` enforces this).

### Sazid: DevOps, Testing & Applink

- Applink provisioning and approval emails; `ApplinkClient`, callbacks, OTP + Subscription, CaaS,
  SMS (alerts, MO keywords, delivery reports) and USSD, all server-side.
- Backend and database deployment, HTTPS, static egress IP, environment and secret management, CI.
- Test plan, Applink mock and live tests, RBAC and tenant-isolation regression, mobile device
  checks, security review, demo video and final submission.
- Never commit or bundle credentials; mock mode must keep working; never claim an API is live
  without recorded evidence.

## Dependencies

| From → To | What is agreed | Tasks |
|---|---|---|
| Tayeb → Pantha | Request/response schemas for every endpoint the app calls; mobile sign-in and Bearer writes | BE-01, BE-02, BE-11 |
| Pantha → Samprity | Engine input/output contract; the engine stays pure and independently testable | EN-08, BE-10 |
| Samprity → Tayeb | Financial result fields the app shows (risk, timeline, shortfall, counter-terms) | EN-08 |
| Pantha → Sazid | Callback routes, durable jobs, auth for `/api/v1/applink/*`, provider response formats | BE-04, SD-02 |
| Sazid → everyone | Deployed backend URL, integration tests, blocker reports, end-to-end verification | OPS-01, QA-02, QA-07 |

Critical path: **SD-04** (approval takes 2+ days) and **BE-01** first, then **BE-03 → BE-04 → BE-05**
for the first Applink flow, with **OPS-01** for a public HTTPS backend. One owner per
implementation: shared contract files (`mobile/src/lib/api/*.ts`, `docs/appquest/APPLINK-INTEGRATION.md`,
`backend/orderfit_mobile/contracts/`) change only in a PR reviewed by both sides.

## Definition of Done

A task is `done` only when all of these hold:

1. Its "Done when" in `tasks.json` is true.
2. Evidence is recorded: test names and results, a PR or commit, screenshots or device recordings.
3. Checks for the changed area pass (see README **Checks**).
4. Contracts and docs touched by the change are updated in the same PR.
5. No secrets, real subscriber data or private financial documents are committed.

Partially implemented work stays `in_progress`; ready-for-check work is `review`; waiting on
someone else is `blocked` with a note. "Prior work" tasks verify code from the first commit and
need test evidence from this repository, not from the earlier project.

## Progress tracking

```sh
python scripts/tasks.py mine Sazid
python scripts/tasks.py start QA-02
python scripts/tasks.py done QA-02 --evidence "pytest tests/test_applink_client.py: 14 passed, PR #12"
python scripts/tasks.py block BE-05 --note "waiting for Applink approval (SD-04)"
python scripts/tasks.py status        # weighted % per member
```

Completion = done weight ÷ total weight, per member and overall. Weights: 1–2 small, 3 normal,
5 large or critical-path. Priorities: P0 needed for submission, P1 important, P2 nice to have.
Change owners, weights or priorities only by team agreement, in their own commit.

## Communication and integration

- Daily: each member posts what changed, what is next and any blocker; mark blockers in the tracker.
- Contract first: agree a schema in a PR before both sides build against it.
- Integrate early: merge small PRs to `main` daily rather than one large merge near the deadline.
- Sazid runs the full check list and an end-to-end mock run before each demo or submission.

## Git workflow

| Branch | Owner |
|---|---|
| `main` | Stable, tested; changes arrive only through reviewed pull requests |
| `dev/frontend` | Tayeb |
| `dev/backend` | Pantha |
| `dev/financial-ai` | Samprity |
| `dev/devops-applink` | Sazid |

- Short-lived feature branches off your `dev/*` branch or `main` are fine; open PRs into `main`.
- Small, meaningful commits; add `[done ID]` or `[start ID]` tags when a commit changes task status.
- At least one reviewer per PR; shared interfaces need the other side's review.
- Run the checks for the areas you changed before pushing. No direct pushes to `main`.
- Never commit API keys, passwords, `.env` files or private keys.

## Testing responsibilities

| Area | Writes tests | Verifies end to end |
|---|---|---|
| Mobile screens, lint, typecheck | Tayeb | Sazid (device checklist, QA-03) |
| API, RBAC, RLS, approvals, audit | Pantha | Sazid (QA-07) |
| Engine and AI guards | Samprity | Sazid (integration with API) |
| Applink client and callbacks | Sazid | Sazid (mock, then Limited Production, QA-02, QA-04) |

## Current progress

The live figures are in the README's [Team progress](README.md#team-progress) section and in
[TASKS.html](TASKS.html), both regenerated from `tasks.json`.
