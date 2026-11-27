# 02: Mobile signup and session lifecycle

Status: resolved
Category: bug
Blocked by: None (can start immediately)
Audit findings: B-01, B-03, B-06, M-03, M-04

## What to build

Sign up and use the correct business safely, including after connectivity is lost.

## Acceptance criteria

- [ ] Persisted signup-specific per-source and service-wide limits apply before hashing. Failed attempts count and duplicate-account errors remain generic.
- [ ] Database-invalid names produce a typed validation error, and signup stops collecting unused fields in the UI.
- [ ] A sole membership opens automatically. Multiple memberships require authorized selection. Switching clears previous business data and navigation state.
- [ ] Offline sign-out immediately clears local access. Server revocation has a separate outcome and late responses cannot restore the session.

## Answer

Implemented on branch `ticket/remediation-02` (`9f4a205`), merged into `feat/integration-audit-remediation` at `dbd0954`. Added persisted pre-hash signup admission limits (`signup:peer` and `signup:global`), DB `DataError` -> `422 INVALID_INPUT` mapping, generic `409 EMAIL_IN_USE`, removed unused signup UI inputs, and added mobile multi-business selection/switching (`select-business.tsx`) and immediate offline sign-out with epoch guards. Verified with `ruff`, `pytest` (`test_identity_signup.py`, `test_openapi_contract.py`), `npm run typecheck`, `npm run lint`, and `check-session-lifecycle.mjs`. Disposable PostgreSQL and native device checks remain gated on Docker Desktop / native runtime.
