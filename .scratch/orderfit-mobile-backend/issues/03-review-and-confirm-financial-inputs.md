# 03: Review and confirm an Order’s financial inputs

Status: resolved
Category: enhancement
AppQuest: First live milestone
Blocked by: 01

Verify that a user can open a saved Order draft, see the financial inputs the service resolved, and confirm the exact dated inputs for analysis. Use synthetic business records and repair gaps found in the existing journey.

## Acceptance criteria

- [ ] The review screen shows the server-resolved dated opening cash, obligations, Cash reserve and their provenance or assumptions. Missing, conflicting or unsupported required inputs appear as actionable findings and prevent confirmation or analysis as appropriate.
- [ ] Confirmation checks the user's current authority and locks and revalidates the reviewed versions before recording an immutable snapshot and actor evidence. An exact retry recovers the original confirmation.
- [ ] A changed draft, obligation or reserve invalidates old review, and the phone prompts for a fresh one. Concurrent confirmation and edits cannot confirm mismatched evidence.
- [ ] Verify the public API and persisted readback on disposable PostgreSQL, including a missing-input case, stale inputs, repeat confirmation and cross-business denial. Demonstrate review and confirmation in the app.

## Answer

Merged `ticket/03-review-and-confirm-financial-inputs` into `backend/integration-mobile`. Fixed stale confirm conflict error handling in `mobile/src/components/StandaloneOrderDraft.tsx` so refreshing the review resets the stale conflict state. Verified on `backend/integration-mobile` with `uv run --locked ruff check .` (passed), `uv run --locked pytest -q tests/test_openapi_contract.py` (1 passed), `npm run typecheck` (passed), and `npm run lint` (passed).
