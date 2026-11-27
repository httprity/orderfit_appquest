# 06: Legacy record lookup and read recovery

Status: resolved
Category: bug
Blocked by: None (can start immediately)
Audit findings: L-02, L-05, L-06, L-07, L-08

## What to build

Resolve records beyond the first page and recover transient read failures.

## Acceptance criteria

- [ ] Customer labels and supported Order references resolve through scoped reads beyond the initial collection page.
- [ ] Overview Retry reissues the request. Order review distinguishes permission, readiness and transient failure and exposes retry where appropriate.
- [ ] Authorized users can page through action history beyond the previous limit, with visible continuation and end states.

## Answer

Implemented on branch `ticket/remediation-06` (`c578c6f`), merged into `feat/integration-audit-remediation` at `2f9ee9e`. Added `public_ref` deal lookup filter and `cursor` pagination on `GET /deals/{deal_id}/actions` in `backend_legacy`, plus `resolveDealId`, `classifyReviewError`, `listActionsPage`, Overview `Reload` fix, and action-history continuation/end states in `web`. Verified with `backend_legacy` `ruff` + `pytest`, and `web` `npm test` (152 passed) + `npm run typecheck`. Live PostgreSQL and Playwright E2E remain for combined/browser verification.
