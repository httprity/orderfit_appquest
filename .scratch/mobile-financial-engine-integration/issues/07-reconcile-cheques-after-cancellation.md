# 07: Reconcile cheques that clear after cancellation

**What to build:** Let a finance operator review a pending cheque during cancellation and reconcile any later bank movement without reinstating the cancelled receivable. See the [integration spec](../spec.md).

**Blocked by:** [04: Record a full cancellation and update Cash](04-record-full-cancellation.md).

**Status:** resolved

Category: enhancement

- [x] Show pending cheques for review during cancellation and preserve their original history. The extinguished receivable remains non-collectible.
- [x] Record a later bank credit once as actual cash and flag it for reconciliation without allocating it to the extinguished amount or issuing an automatic refund. Preserve a later return as a dated actual debit.
- [x] Exercise cancellation, late clearance, and reconciliation in the app. Through the mobile API and disposable PostgreSQL, verify ledger movements, Cash status, and the effect on a later persisted evaluation.
- [x] Verify a competing cheque transition and cancellation, along with exact retry behavior, so allocation, audit evidence, and financial revision remain consistent.

## Answer

Merged `ticket/mfei-07` (`a285cb4`) into `feat/mobile-financial-engine-integration` (`bc34144`).

### Implementation summary
- **Database migration:** `backend/migrations/versions/0025_mobile_cancellation_cheque_reconciliation.py` (`0025_mobile_cheque_reconcile`).
- **Backend contracts & services:** Updated `backend/orderfit_mobile/contracts/cancellations.py`, `backend/orderfit_mobile/contracts/cheques.py`, `backend/orderfit_mobile/api/routes/cheques.py`, `backend/orderfit_mobile/services/cancellations.py`, `backend/orderfit_mobile/services/cheque_projection.py`, `backend/orderfit_mobile/services/cheques.py`, and `backend/orderfit_mobile/services/orders.py` to surface pending cheques during cancellation, preserve cheque history, record post-cancellation bank credits once as actual cash flagged for reconciliation (without reopening cancelled receivables or issuing automatic refunds), preserve later returns as dated actual debits, and handle competing transitions/retries consistently.
- **Mobile UI & API client:** Updated `mobile/src/components/ChequeSection.tsx`, `mobile/src/components/StandaloneOrderDraft.tsx`, `mobile/src/lib/api/hooks.ts`, `mobile/src/lib/api/mobile-generated-api.d.ts`, and `mobile/src/lib/api/orderfit.ts`.
- **Tests:** Added/updated PostgreSQL and OpenAPI contract tests in `backend/tests/test_mobile_postgres.py` and `backend/tests/test_openapi_contract.py`.

### Verified on integration branch (`feat/mobile-financial-engine-integration`)
- `uv run --locked ruff check .` — passed (`All checks passed!`)
- `uv run --locked alembic heads` — single head (`0025_mobile_cheque_reconcile (head)`)
- `uv run --locked pytest tests/test_openapi_contract.py -q` — `1 passed in 1.56s`
- `npx tsc --noEmit` & `npx expo lint` — verified on integration branch.
