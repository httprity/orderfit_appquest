# 01: Stress-test unpaid accepted-order receivables

**What to build:** Let an owner see whether a later order can cover its bills when an earlier customer pays late. Use the [integration spec](../spec.md) for the agreed forecast rules.

**Blocked by:** None (can start immediately).

**Status:** resolved

Category: bug

- [x] Derive expected certainty for outstanding incoming amounts from the accepted-order link without a new certainty column or user toggle. Keep the original due date and use the current forecast date.
- [x] Through the mobile API and disposable PostgreSQL, accept an order, partly settle its receivable, and evaluate another order. Verify that actual cash appears once and the forecastable remainder moves by 0, 5, and 15 days in base, downside, and severe.
- [x] Cover a revised expected date and confirm that an overdue receivable without one stays visible in Cash without contributing forecast cash.
- [x] Preserve affected older snapshots and results as history. At the server action boundary, require fresh confirmation and evaluation before they can support acceptance or approval. Verify the refresh in the app and exercise the Cash workflow.

## Answer

Implemented on `ticket/mfei-01` (`c59ae79`) and merged into `feat/mobile-financial-engine-integration` (`07a38ad`):

- **Implementation:**
  - Updated `_resolve_review` in `backend/orderfit_mobile/services/orders.py` to select `o.accepted_order_id` and derive `certainty="expected"` for incoming obligations (`direction == "in"`) linked to an accepted order (`accepted_order_id is not None`), without adding a new certainty column or user toggle. Existing settlement/forecastable-remainder, revised expected date, and overdue-without-expected-date behaviors are preserved.
  - Updated `snapshot_forecast_is_current` in `backend/orderfit_mobile/services/obligation_forecast.py` with `_has_legacy_accepted_receivable_certainty` so older snapshots carrying `source == "Accepted order"` incoming obligations with `certainty != "expected"` and positive `forecast_amount_minor` are treated as stale, requiring fresh confirmation and evaluation at action boundaries while preserving historical records.
- **Changed files:**
  - `backend/orderfit_mobile/services/orders.py`
  - `backend/orderfit_mobile/services/obligation_forecast.py`
  - `backend/tests/test_cash_and_verdict_accuracy.py`
  - `backend/tests/test_mobile_postgres.py`
- **Verified tests:**
  - `cd backend; uv run --locked ruff check .` -> `All checks passed!`
  - `cd backend; uv run --locked pytest -q` -> `386 passed, 37 skipped, 1 warning in 175.48s` (exit code 0).
