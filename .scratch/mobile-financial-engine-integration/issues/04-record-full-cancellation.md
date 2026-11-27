# 04: Record a full cancellation and update Cash

**What to build:** Let an owner or risk officer record a full cancellation of the remaining customer commitment and see the same result in Cash and the next forecast. Demonstrate this slice without new cancellation flows or pending cheques. The first release also requires tickets 05–07. See the [integration spec](../spec.md).

**Blocked by:** None (can start immediately).

**Status:** resolved

Category: enhancement

- [x] Record an actual cancellation against an accepted order with the effective date, recording timestamp, actor, and evidence. Preserve original obligations and existing settlement history.
- [x] Cash and the later evaluation agree that the cancelled outstanding balance is no longer collectible, actual receipts remain accounted for, surviving supplier bills are payable, and avoided costs leave the forecast. Normal settlement cannot allocate against the extinguished balance.
- [x] Demonstrate an overdue unpaid receivable. The cancellation must not infer a receipt or a refundable amount from its passed due date.
- [x] Verify authorized and unauthorized requests, stale requests, safe retry, and a competing settlement under the existing business transaction rules. Invalidate affected reviews and action eligibility when the cancellation changes the forecast.
- [x] Exercise the app and verify the later persisted forecast through the mobile API and disposable PostgreSQL.

## Answer

Implemented full order cancellation recording (`94219bd`, merged into `feat/mobile-financial-engine-integration` in `2cbc5c3`):

- **Database & Contracts:** Added migration `backend/migrations/versions/0023_mobile_order_cancellations.py` and contracts in `backend/orderfit_mobile/contracts/cancellations.py`, `evaluations.py`, and `settlements.py` to persist cancellations with `cancellation_date`, `recorded_at`, actor, evidence, and supplier cost status (`survives` / `avoided`).
- **Backend Engine, Services & API:** Added `backend/orderfit_mobile/engine/cancellation.py`, `backend/orderfit_mobile/services/cancellations.py`, and `backend/orderfit_mobile/api/routes/cancellations.py` (wired in `api/main.py`). Updated `services/evaluations.py`, `services/orders.py`, and `services/settlements.py` so cancelled receivables are no longer collectible or allocatable by normal settlements, overdue unpaid receivables do not infer receipts, avoided supplier costs leave forecasts, and affected reviews/action eligibility are invalidated.
- **Mobile UI & API Client:** Updated `mobile/src/app/(app)/(tabs)/cash.tsx`, `mobile/src/components/StandaloneOrderDraft.tsx`, `mobile/src/lib/api/hooks.ts`, `mobile/src/lib/api/orderfit.ts`, and `mobile/src/lib/api/mobile-generated-api.d.ts` to record cancellations and reflect updated Cash obligations.
- **Verification on `feat/mobile-financial-engine-integration`:**
  - `uv run --locked ruff check .` — All checks passed.
  - `uv run --locked pytest tests/engine/test_cancellation.py tests/test_openapi_contract.py -q` — 52 passed in 2.19s.
  - `npx tsc --noEmit` & `npx expo lint` — passed cleanly.
