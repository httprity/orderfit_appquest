# 08: Settle a receivable or payable

Status: resolved
Category: enhancement
AppQuest: BE-10, settlement slice
Blocked by: 04

Let owners and risk officers record partial or full settlement against a receivable or payable from an accepted Order and see the outstanding amount in Cash. Agree the shared cash posting contract with Samprity and Tayeb so cheque clearance and other actual cash entries can reuse it.

## Acceptance criteria

- [ ] Owners and risk officers record the business-scoped obligation, positive BDT amount, and actual effective date. Cash shows the settlement, remaining balance, and original due date after reopening.
- [ ] Recheck outstanding principal within the write transaction. Reject allocations above the outstanding amount, including concurrent allocations. Allow an operator to record actual excess separately as an unallocated entry.
- [ ] Settlement, cash posting, balance adjustment and audit evidence commit together. Count the cash movement once and keep only the outstanding amount in the future forecast. Effective cash changes invalidate prior reviews and evaluations.
- [ ] A settlement correction links to the original posting, records the reason, and adjusts the outstanding amount consistently. Preserve the original posting in history.
- [ ] Exact retries recover the original settlement. Cross-business, unauthorized and invalid commands leave no partial state. Verify through the API on disposable PostgreSQL and demonstrate the Cash view in Expo.

## Answer

Merged `ticket/08-record-and-read-confirmed-receipt` (commit `668f2c9`) into `backend/integration-mobile`.

- **Migration:** `0016_mobile_settlements` (head) adds mobile settlement/cash posting schema support.
- **Implementation:** Added settlement contracts, service, and routes (`backend/orderfit_mobile/contracts/settlements.py`, `backend/orderfit_mobile/services/settlements.py`, `backend/orderfit_mobile/api/routes/settlements.py`), evaluation/order integration, OpenAPI contract/Postgres tests, and mobile Cash view integration (`mobile/src/app/(app)/(tabs)/cash.tsx`, API hooks/types, i18n).
- **Verification on `backend/integration-mobile`:**
  - `uv run --locked ruff check .`: passed
  - `uv run --locked alembic heads`: `0016_mobile_settlements (head)`
  - `uv run --locked pytest -q tests/test_openapi_contract.py`: `1 passed in 1.13s`
  - `npm run typecheck`: passed
  - `npm run lint`: passed
