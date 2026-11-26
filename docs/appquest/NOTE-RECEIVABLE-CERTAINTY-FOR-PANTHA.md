# Note for Pantha: accepted-order receivables never get the late-payment stress

**From:** Samprity (Financial Engine & AI), 2026-11-26. **Type:** observation, no code changed.
**Checked on:** `md-sazid9089/orderfit_appquest` main at `cd5947c`.

## What happens today

1. `services/order_acceptance.py` turns an accepted order into `mobile.obligation` rows:
   a customer receivable (`in`) and, if present, a supplier payable (`out`).
2. `mobile.obligation` (migration `0004`) and `ObligationView` have no `kind` or
   `certainty` column.
3. `services/evaluations.py::_to_engine_input` therefore falls back to
   `kind = "ar_collection"` and `certainty = "confirmed"` for every incoming obligation.
4. In the engine (`engine/stress.py`), the AR-delay stress only moves `ar_collection`
   events that are **not** `confirmed`.

So the downside (`ar_delay_days=5`) and severe (`ar_delay_days=15`) scenarios set in
`_to_engine_input` never move any baseline receivable. That includes receivables from
previously accepted orders, and every other incoming obligation.

## Why it matters

"Confirmed" means the cash is certain on that date, for example a cleared transfer. An
accepted order's customer payment is a promise. The stress exists for exactly that case.

Example: an accepted order's customer owes 200,000 on 10 Dec, and payroll of 250,000 is due
on 12 Dec. As `confirmed`, the money arrives on 10 Dec in every scenario. As `expected`,
severe moves it to 25 Dec, so cash on 12 Dec is 200,000 lower.

The effect is on how the scenarios read, not on a single formula:

- The lowest balance, headroom, first shortfall date and absolute gap below the reserve in
  downside and severe are **too optimistic** whenever accepted orders are pending.
- The baseline-relative order test (`min(R, baseline trough)`) moves with the baseline, so
  the new order's "order-caused" days can change in either direction. Today they are computed
  against a baseline that never slips.

## Options (your call)

| Option | What it means |
|---|---|
| A. Store certainty on obligations | Add `certainty` (and optionally `kind`) to `mobile.obligation`, set `expected` for accepted-order receivables, pass it through the snapshot and `_to_engine_input` |
| B. Derive it at mapping time | Keep the table and map obligations with `accepted_order_id` and `direction = in` to `certainty = "expected"` in `_to_engine_input`. This needs the link in the snapshot |
| C. Keep as is, on purpose | Record why accepted-order receivables count as certain, and show that in the app's assumptions |

Option A is the most explicit and also lets owners mark a real cleared receipt as
`confirmed`. Any change alters evaluation results for businesses with accepted orders, so it
needs its own test, for example one accepted order with a receivable inside the severe
window.

## Engine side

The engine needs no change. It already treats `expected` and `assumed` receivables as
stressable and `confirmed` ones as fixed. EN-06 (order cancellation, research only) would
also need the `accepted_order_id` link to name an accepted order's events. See
`docs/architecture/orderfit/EN-06-RESEARCH.md`, section 11.
