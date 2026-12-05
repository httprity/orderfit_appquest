# 08: Verify the coordinated API and mobile rollout

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [04: Accept saved terms into the cash ledger](04-exact-acceptance.md), [05: Preview revised terms with Fit](05-fit-preview.md), [06: Ask OrderFit about a confirmed order](06-ask-template.md), [07: Show the shared cash forecast on Home and Cash](07-shared-cash-forecast.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Verify the revised API and mobile flow together, with traceable release evidence from each target environment.

## Acceptance criteria

- [x] Record backend lint and suite results, mobile lint and typecheck, and disposable PostgreSQL results including a forward migration from older data. Capture actual environment and revision for each result.
- [ ] On an installed app, walk through legacy draft review, a withheld assessment and multi-flow acceptance with persisted readback. Verify scenario labeling, stale recovery, roles, cache clearing, Fit and template Ask.
- [ ] In the authorized hosted test environment, verify migration, client/API compatibility, operation and revision behavior, tenant isolation and persisted acceptance.
- [x] Use the AppQuest tracker for actual evidence. Record local, PostgreSQL, installed-app and hosted outcomes separately, and flag any unavailable verification. Live-provider evidence has its own ticket.

## Verification evidence

### Disposable PostgreSQL

On 2026-12-04, Windows PowerShell and Python 3.12.13 ran
`backend/tests/test_mobile_postgres.py` with `ORDERFIT_MOBILE_TEST_DOCKER=1`
and `-k "financial_ai_forward_upgrade or customer_creation_replays"`.
Both tests passed (47 deselected) against fresh, loopback-only Docker containers
using `postgres:17-alpine` at digest
`sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`.
The rehearsal used release source `f5db29d` plus the test in this change.

The forward-upgrade regression populates `0030_mobile_decision_reports` with
a legacy draft and a historical acceptance, then applies Alembic through
`0034_mobile_accepted_schedule`. It verifies legacy terms through the current
order service and compares the original draft, snapshot, evaluation,
acceptance and obligation rows after migration. The restricted runtime login
verifies unset coverage and policy defaults, writes the new coverage, policy,
explicit terms and schedule-line columns, and confirms cross-tenant read
isolation for orders and obligations. The customer-creation test separately
exercises the fresh-head fixture.

### Integrated verification

On 4 December 2026, the final implementation revision `a946300` passed all
856 backend tests on Windows with Python 3.12.13 and Docker Engine 29.9.3.
The run used `ORDERFIT_MOBILE_TEST_DOCKER=1` and included the populated
forward-migration rehearsal. Backend Ruff passed. Mobile lint and typecheck
passed with Node 24.22.3, and regenerating the mobile OpenAPI types with
openapi-typescript 7.10.1 matched the committed declarations. The reference
calculator verified 22 cases and its self-test reported zero failures.

### Pending release gates

The installed-app walkthrough and verification in an authorized hosted test
environment still require evidence. Provider acceptance remains open in
[ticket 09](09-ask-live-provider.md).
