# 05: Forecast and settle cancellation cash flows

**What to build:** Let a finance operator see agreed cancellation amounts in the forecast and link actual cash to each amount as it is received or paid. See the [integration spec](../spec.md).

**Blocked by:** [04: Record a full cancellation and update Cash](04-record-full-cancellation.md).

**Status:** resolved

Category: enhancement

- [x] Record supported dated refunds, supplier charges, compensation, and resale proceeds as cancellation flows. An agreed flow affects the forecast. Actual cash requires separate evidence and is linked to the flow.
- [x] Base refund eligibility on recorded receipt evidence. An unsupported refund amount produces a reviewable conflict rather than a financial verdict or an actual posting.
- [x] Record an actual partial refund through the app and mobile API. Verify in disposable PostgreSQL that the cash movement appears once on its actual date and only the remainder stays in the next forecast. Verify retry and allocation checks.
- [x] Keep the original projected profit distinct from cancellation cash effects, unrecovered spending, and any confirmed loss supported by the evidence.

## Answer

Merged `ticket/mfei-05` (`2c5afe9`) into `feat/mobile-financial-engine-integration` (`de03e84`).

### Implementation Summary

- **Database & Contracts:** Added migration `0024_mobile_cancellation_flows.py` and updated cancellation, evaluation, and settlement contracts (`backend/orderfit_mobile/contracts/cancellations.py`, `evaluations.py`, `settlements.py`) to model dated cancellation cash flows (refunds, supplier charges, compensation, resale proceeds) and link actual settlement cash movements to those flows.
- **Backend Services & API:** Updated `backend/orderfit_mobile/api/routes/cancellations.py` and `services/cancellations.py`, `evaluations.py`, `orders.py`, and `settlements.py` to:
  - Record agreed dated cancellation flows for forecasts while requiring separate cash evidence for actual postings.
  - Validate refund eligibility against recorded receipt evidence, surfacing unsupported refund amounts as reviewable conflicts.
  - Support partial refund settlement with idempotent retry and allocation checks so settled cash appears once on its actual date and only the remaining balance stays in subsequent forecasts.
  - Keep original projected profit distinct from cancellation cash effects, unrecovered spending, and confirmed loss.
- **Mobile UI & API Client:** Updated `mobile/src/app/(app)/(tabs)/cash.tsx`, `mobile/src/components/StandaloneOrderDraft.tsx`, `mobile/src/lib/api/hooks.ts`, `mobile/src/lib/api/orderfit.ts`, and `mobile/src/lib/api/mobile-generated-api.d.ts` to expose cancellation flow forecasting and settlement in Cash and order views.

### Changed Files

- `backend/migrations/versions/0024_mobile_cancellation_flows.py`
- `backend/orderfit_mobile/api/routes/cancellations.py`
- `backend/orderfit_mobile/contracts/cancellations.py`
- `backend/orderfit_mobile/contracts/evaluations.py`
- `backend/orderfit_mobile/contracts/settlements.py`
- `backend/orderfit_mobile/services/cancellations.py`
- `backend/orderfit_mobile/services/evaluations.py`
- `backend/orderfit_mobile/services/orders.py`
- `backend/orderfit_mobile/services/settlements.py`
- `backend/tests/test_mobile_postgres.py`
- `backend/tests/test_openapi_contract.py`
- `mobile/src/app/(app)/(tabs)/cash.tsx`
- `mobile/src/components/StandaloneOrderDraft.tsx`
- `mobile/src/lib/api/hooks.ts`
- `mobile/src/lib/api/mobile-generated-api.d.ts`
- `mobile/src/lib/api/orderfit.ts`

### Verified Tests

- `cd backend; uv run --locked ruff check .` — `All checks passed!`
- `cd backend; uv run --locked alembic heads` — `0024_mobile_cancellation_flows (head)`
- `cd backend; uv run --locked pytest tests/test_openapi_contract.py tests/engine/test_cancellation.py -q` — `52 passed in 2.30s`
- `cd mobile; npx tsc --noEmit; npx expo lint` — exited with code 0 (clean)
