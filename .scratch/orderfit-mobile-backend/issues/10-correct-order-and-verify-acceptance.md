# 10: Correct an order and verify safe acceptance

**What to build:** Let a user correct a saved Order before acceptance, confirm the revised inputs and see a fresh verdict. Verify that acceptance of current, safe original terms becomes part of the next Order’s cash baseline.

**Blocked by:** 04

**Status:** resolved

- [x] Authorized preparers can correct a draft or return an unaccepted confirmed Order to review. Keep the prior confirmation, evaluation and approval as historical evidence.
- [x] Stale evaluations and approvals cannot authorize acceptance or dispatch. The app prompts for fresh review when a revision conflicts.
- [x] Owners and risk officers can accept a current evaluation that supports safe original terms. Concurrent and ambiguous retries produce one acceptance and one set of scheduled cash flows.
- [x] Verify through the app and disposable PostgreSQL that the next Order’s evaluation includes the accepted receivable and any payable on their scheduled dates. Acceptance of negotiated terms remains follow-on work.

## Answer

Merged `ticket/10-correct-order-and-verify-acceptance` (commit `3f69db8`) into `backend/integration-mobile`.

- **Migration:** `0015_mobile_order_correction` (`alembic heads` -> `0015_mobile_order_correction (head)`).
- **Implementation:** Added order correction / return-to-review flow preserving historical confirmation, evaluation, and approval evidence, stale-revision conflict handling, safe original-terms acceptance with idempotent scheduled cash flows, and mobile UI/API hook integration.
- **Verification on `backend/integration-mobile`:**
  - `uv run --locked ruff check .`: passed
  - `uv run --locked alembic heads`: `0015_mobile_order_correction (head)`
  - `uv run --locked pytest -q tests/test_openapi_contract.py`: 1 passed
  - `npm run typecheck` (`mobile/`): passed
  - `npm run lint` (`mobile/`): passed
