# 03: Order write and evaluation recovery

Status: resolved
Category: bug
Blocked by: None (can start immediately)
Audit findings: M-05, B-05, R-01

## What to build

Recover Order edits, reopen, confirmation and evaluation after lost responses or restarts.

## Acceptance criteria

- [ ] Persist exact versioned commands before submission. Authorized exact replays return the original receipt before version checks. Changed commands and new stale writes return conflicts. Recovery stays scoped to the original user and business.
- [ ] Original and replayed confirmation receipts use the same UTC representation under a non-UTC database session.
- [ ] Interrupted evaluations are discoverable from the Order and resume against the confirmed snapshot. Expiring claims, guarded finalization and bounded retries handle concurrent workers. Superseded results preserve history without replacing the current verdict.

## Answer

Implemented on branch `ticket/remediation-03` (`a4626f4`), merged into `feat/integration-audit-remediation` at `e7551da`. Added `0022_mobile_order_recovery` migration (`mobile.order_command` + evaluation lease/attempt columns), `Idempotency-Key` command persistence and replay-before-version-check on `PATCH /orders/{order_id}` and `POST /orders/{order_id}/reopen-for-review`, UTC timestamp normalization on confirmation receipts, Order-scoped operation discovery/resumption (`GET /orders/{order_id}/operations`, `POST /operations/{operation_id}/resume`) with expiring leases and bounded retries, and mobile `order-command-store.ts`. Verified with `ruff`, `alembic heads`, `pytest` (`test_order_recovery.py`, `test_openapi_contract.py`), `npm run typecheck`, and `npm run lint`. Disposable PostgreSQL tests remain gated on Docker Desktop.
