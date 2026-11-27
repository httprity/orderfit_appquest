# 03: Order write and evaluation recovery

Status: ready-for-agent
Category: bug
Blocked by: None (can start immediately)
Audit findings: M-05, B-05, R-01

## What to build

Recover Order edits, reopen, confirmation and evaluation after lost responses or restarts.

## Acceptance criteria

- [ ] Persist exact versioned commands before submission. Authorized exact replays return the original receipt before version checks. Changed commands and new stale writes return conflicts. Recovery stays scoped to the original user and business.
- [ ] Original and replayed confirmation receipts use the same UTC representation under a non-UTC database session.
- [ ] Interrupted evaluations are discoverable from the Order and resume against the confirmed snapshot. Expiring claims, guarded finalization and bounded retries handle concurrent workers. Superseded results preserve history without replacing the current verdict.
