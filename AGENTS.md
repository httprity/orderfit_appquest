# OrderFit repository instructions

These instructions apply throughout the repository. Read additional `AGENTS.md` files in the directories you change: `backend/AGENTS.md` supplements this file for backend work; `web/AGENTS.md` contains the frontend's version-specific instructions. Follow the user's current request over repository guidance when they conflict.

## AppQuest 2.0 (mobile + Applink)

The React Native app in `mobile/` (read `mobile/AGENTS.md`) has a dedicated API and PostgreSQL database. Develop the mobile API and Applink integration in `backend/` (read `backend/AGENTS.md`). The original web app and its backend live in `web/` and `backend_legacy/`. Roles, task IDs, Applink rules and the system design are in [docs/appquest](docs/appquest/README.md).

Task status lives in `docs/appquest/tasks.json` and is rendered to `TASKS.html` and the README progress section (`scripts/update_progress.py`). Roles are in `TEAM_ASSIGNMENT.md`. When you start or finish an AppQuest task, update it with `python scripts/tasks.py start|done <ID> --evidence "..."` (or a `[done <ID>]` commit tag) and commit `tasks.json`, `TASKS.html` and `README.md` with the work. Mark done only with evidence that the task's "Done when" holds. Never edit `TASKS.html` or the generated README section by hand.

## Development context and maintenance

Start with [Development](docs/development.md), [Workflows](docs/workflows.md), and
the relevant current contract. For continuation work, read the concise
[development context skill](.agents/skills/orderfit-development-context/SKILL.md).
Reconcile its snapshot with the checkout; it describes the pre-AppQuest web project.
AppQuest progress is tracked only in `docs/appquest/tasks.json` / `TASKS.html`.

## Agent skills

For Applink integration work, read [the Applink skill](.agents/skills/applink/SKILL.md). Agents without automatic skill discovery can open it directly. Apply the OrderFit contracts and sandbox-only execution rules when using the upstream examples.

### Issue tracker

Engineering specs and tickets live in `.scratch/`. See [Issue tracker](docs/agents/issue-tracker.md).

### Triage labels

Local tickets use the default triage roles. See [Triage labels](docs/agents/triage-labels.md).

### Domain docs

OrderFit uses a single-context glossary. See [Domain docs](docs/agents/domain.md) for the guides and ADRs.

## Purpose and working style

OrderFit helps a small business assess whether it can afford an order, compare revised terms and financing, and record human-approved sandbox actions. AI proposes extracted facts and language; a deterministic engine owns financial calculations; an authorized person approves outgoing actions.

Act as an architectural peer reviewer. Before changing behavior, examine the assumptions about data flow, persistence, concurrency, authorization, performance and failure recovery. Explain material trade-offs and recommend a simpler or safer pattern when evidence supports it. Fix the underlying cause rather than layering exceptions over broken contracts. Keep momentum: resolve routine reversible implementation choices yourself within the authorized task.

Prefer small, cohesive modules and explicit interfaces. Avoid speculative abstractions, unrelated rewrites and new infrastructure without a concrete requirement. Do not turn every change into a redesign or impose new approval steps for ordinary development work.

## Read before backend implementation

1. Inspect the current branch, HEAD, working-tree changes and applicable scoped instructions. Preserve existing user changes; do not switch branches, reset, clean or overwrite work to match a document.
2. When changing a contract, read the relevant file in `docs/contracts/` and `docs/architecture/orderfit/`, and the AppQuest task in `docs/appquest/tasks.json`. Record progress there; do not create a fictional history of completed work.
3. Inspect the current files for the capability you are changing, including its producers, consumers, database rules and tests. Historical documentation is evidence to reconcile, not proof of current implementation.

When sources disagree, separate the current implementation from the intended behavior. Use the architecture docs, ADRs and reference fixtures to establish intent; use current SQL/code for actual constraints. Resolve discrepancies with a documented decision, forward migration and tests where needed. Never silently change financial meaning to fit a column or UI mock.

## Repository map

- `backend/`: Mobile Python API, PostgreSQL migrations and tests.
- `backend_legacy/`: Original web API, worker, financial engine and database migrations.
- `mobile/`: React Native (Expo) app for iOS and Android; the AppQuest deliverable.
- `web/`: Next.js web app; the reference the mobile screens are ported from.
- `docs/appquest/` and `TASKS.html`: AppQuest roles, tasks, Applink integration and system design.
- `docs/architecture/orderfit/`: revised requirements, architecture, ADRs and financial contracts.
- `docs/architecture/orderfit/fixtures/`: executable reference calculator, cases and expected results.
- `docs/database/`: database design.
- `data/` and `scripts/`: synthetic/demo inputs and helper scripts; inspect for stubs before relying on them.
- `backend/compose.yaml`: Local mobile API and its dedicated PostgreSQL.
- `docker-compose.yml`: Local legacy web runtime. CI is switched off for now; run the checks in `README.md` locally before pushing.

## Shared development rules

- Define integration contracts before implementing their producers and consumers: types, units, IDs, dates, nulls, enums, permissions, errors, versions, idempotency and representative valid/invalid examples.
- Keep one confirmed-input pipeline and one deterministic financial engine across initial assessment, what-if, negotiation and reply reassessment. Do not create browser or API copies of financial formulas.
- Separate business workflow state, numerical verdict, review flags and background-operation state. A technical timeout is not a financial rejection.
- Preserve original documents and immutable decision/approval evidence. Corrections create reviewed revisions with provenance.
- Do not invent missing dates, cash receipts, offer approvals or account verification. Represent missing, conflicting, unsupported and stale data explicitly.
- Execution is sandbox-only under the current plan. Real email, bank, payment or lender integrations require separately authorized scope and contracts.
- Authentication, tenant isolation, human approval, stale-input rejection and audit requirements are system invariants. They cannot be disabled by a UI toggle, AI instruction or generic override.
- Keep frontend types and API contracts aligned. Clear authenticated caches on logout/business change. A demo timer, localStorage flag or health response is not proof of a persisted business operation.
- Follow `web/AGENTS.md` before frontend edits and consult the installed framework documentation it identifies. Do not modify its generated guidance as part of unrelated backend work.

## Secrets, data and infrastructure

Do not print or commit credentials, cookies, raw account secrets or private financial documents. Prefer sanitized examples. Inspect configuration names/defaults without dumping environment files. If tracked secret files are found, preserve local contents while correcting tracking/ignore rules within scope; report confirmed exposure and required rotation without revealing values. Do not rewrite Git history automatically.

Use isolated disposable databases for destructive SQL, migration rollback and concurrency tests. Verify the actual target before execution. Never use a configured/shared application database merely because its URL is available. Runtime services must not use migration-owner, superuser or cross-tenant admin credentials.

Do not claim local database, hosted database, provider, Docker, browser or restore acceptance based on another environment's report. When infrastructure is unavailable, complete independent work and identify the exact check that remains unverified.

## Verification and handoff

Run checks appropriate to the changed behavior. Preserve meaningful existing tests; do not weaken assertions, skip failures or regenerate expected financial outputs just to pass. Add focused regression tests for material bugs, authorization boundaries, financial semantics and recovery behavior. Documentation-only changes need link/path/consistency checks rather than unrelated application test runs.

Keep checks proportionate. A reference-calculator pass does not establish API/database integration; image build success does not establish a running deployment. Distinguish checks executed now, repository-reported results and checks not run.

At implementation handoff, state what changed and why, relevant checks/results, remaining risks or blockers, and the next phase. Update the progress file with actual evidence. Mark a phase complete only when its acceptance gate is met; do not claim production readiness while required gates remain unverified.
