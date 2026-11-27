# 04: Approver handoff and receipt discovery

Status: resolved
Category: bug
Blocked by: None (can start immediately)
Audit findings: M-08

## What to build

Find and review a bundle prepared by another user, then retrieve the sandbox receipt.

## Acceptance criteria

- [ ] A commercial lead prepares a bundle and a separate authorized approver can find the exact saved revision from the Order after reopening the app.
- [ ] Approval requires existing authorization and session-bound step-up. Unpermitted roles and other businesses are denied. Superseded bundles cannot be approved.
- [ ] Authorized users can rediscover the sandbox receipt after navigation or restart.

## Answer

Implemented on branch `ticket/remediation-04` (`9de6972`), merged into `feat/integration-audit-remediation` at `275efc2`. Added Order-scoped bundle discovery (`GET /businesses/{business_id}/orders/{order_id}/bundles`), superseded bundle `409 BUNDLE_SUPERSEDED` guard, and mobile Order-scoped approver handoff & sandbox receipt rediscovery. Verified with `ruff`, `pytest` (`test_openapi_contract.py`, `test_bundle_discovery.py`), `npm run typecheck`, `npm run lint`, and `check-sandbox-execution.mjs`. Disposable PostgreSQL and native device checks remain gated on Docker Desktop / native runtime.
