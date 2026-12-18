# engine-0.8.0 handoff: business ledger, settlement, baseline forecast and plan discovery

Phase 3 of the Financial Engine work on `dev/financial-ai`. Nothing is committed, pushed,
merged or deployed. P-06, engine-0.6.0 and engine-0.7.0 are kept unchanged except where this
document lists an intentional change (section 15).

Scope: Financial Engine modules (`backend/orderfit_mobile/engine/`), engine tests and financial
documentation only. No API route, mapper, database model, migration, authentication, acceptance
service, frontend, transport contract, deployment or Applink file was changed.

## 1. Summary

| Brief item | Result |
|---|---|
| 1. Cost-overrun decision | Exposure per cost: `variable`, `fixed`, `unknown` (stressed conservatively, with a condition). P-08 kept. |
| 2. Optimizer audit | Monotonicity proof checked against all ten listed items; scans are never labelled exact; plan ids say `scanned_advance_…`. |
| 3. Event identity and provenance | Stable ids (`txn:<id>`, `obl:<id>`), `origin`, `source_id`, `order_id`, `reverses_event_id`; explicit-link checks. |
| 4. Opening cash | Defined as the closing balance of `balance_date`; transactions placed by posting date only. |
| 5. Settlement | Full, partial, many-to-one, one-to-many, overpayment, reversal, duplicate detection. |
| 6. Business baseline | `reconcile` plus `with_business_baseline`; drafts excluded; the proposed order is counted once. |
| 7. Confirmed-order re-evaluation | `reevaluation_input`: replaces only unsettled planned events and keeps the money already moved. |
| 8. Baseline forecast | `forecast_baseline`: 30-day (1 to 366) overview on the evaluator's own simulation; P-06 claims. |
| 9. Freshness | `stamp` and `freshness`, with component-level stale reasons; Pantha's atomic check is specified below. |
| 10. EN-06 and EN-07 | Interactions checked and tested; new double-count blocks. |
| 11. Order fitting | Existing search audited; bounded discovery `recommend_plans` added; limits and optimality documented. |
| 12. Tests | 104 new engine tests; 457 engine tests pass; legacy equivalence 26/26. |

## 2. Event identity and provenance

Every baseline event produced from the ledger has a stable id and provenance. The backend may
also send these fields itself. They are optional on `EventInput`, so existing inputs keep their
hash.

| Field | Meaning |
|---|---|
| `id` | `txn:<transaction id>` for a posted transaction, `obl:<obligation id>` for an obligation's outstanding balance. Ledger ids may not contain `:` or `#`. |
| `origin` | `actual_transaction`, `expected_receipt`, `expected_payment`, `order_commitment`, `financing_disbursement` or `financing_repayment`. |
| `source_id` | The ledger transaction or obligation id. |
| `order_id` | The confirmed order the event belongs to. |
| `reverses_event_id` | The posted transaction reverses that baseline event (a returned cheque already on the statement). |

Classes in the brief, and where they appear:

| Class | Representation |
|---|---|
| Actual posted cash transactions | `ActualTransaction`, then opening balance, brought forward or a `txn:` event with origin `actual_transaction`, always `confirmed` and never stressed |
| Expected receipts / payments | `Obligation` with outstanding balance, then an `obl:` event with origin `expected_receipt` or `expected_payment` |
| Accepted order commitments | Obligations of a confirmed, completed or cancelled order, with origin `order_commitment` |
| Proposed order events | The order under evaluation (`EngineInput.order`), never in the baseline (scope `order`, ids unchanged) |
| Financing disbursements / repayments | Loan obligations, with origin `financing_disbursement` or `financing_repayment`; offer and hypothetical financing events keep their engine-0.7.0 ids |
| Settlement events | `Settlement` records that allocate a transaction to an obligation; the cash is the transaction, the effect is the reduced outstanding balance |

Relationships come only from explicit ids: a settlement's `transaction_id` and `obligation_id`,
a transaction's `reverses_transaction_id`, an `order_id`, or a `LinkedPayment`. Matching amounts,
dates, invoice text or names never create a link
(`test_amounts_and_names_never_create_a_link`).

## 3. Opening-balance semantics

`opening.amount_minor` is the reconciled closing balance of `opening.balance_date`: every
actual transaction posted on or before that date is already in it. The forecast starts at the
beginning of `as_of`, which must be after `balance_date`. Each transaction is placed by its
posting date only, so it is counted exactly once:

| Posted | Treatment |
|---|---|
| On or before `balance_date` | Inside the opening balance (no event) |
| After `balance_date`, before `as_of` | Brought forward: added to cash on hand |
| On or after `as_of` | Confirmed baseline event on its posting date |

Cash on hand = opening balance + net brought-forward transactions. This becomes the engine's
`opening_balance`.

A received advance is never excluded because of a status flag. On an explicit payment plan,
`received` lists `LinkedPayment`s (transaction id, amount, posting date). Posted before `as_of`,
the money is in the opening balance; posted on or after `as_of`, it must be the baseline event
whose `source_id` is that transaction (`E-LINKED-PAYMENT-NOT-IN-BASELINE` otherwise). The legacy
shorthand `advance.status = "received"` cannot be reconciled with a transaction, so it keeps the
conditional `RECEIVED_ADVANCE_IN_OPENING_BALANCE`. The model forbids using both forms together.

## 4. Settlement rules (`ledger.reconcile`)

- outstanding = amount − effective settlements. A settlement stops being effective when its
  transaction is reversed.
- **Full settlement**: outstanding 0, so no future event (`settled`).
- **Partial settlement**: one event for the outstanding balance on the expected or due date
  (`partly_settled`).
- **Multiple payments** against one obligation, and **one payment across several explicitly
  linked obligations**, both work through separate settlement records.
- **Overpayment** (settlements above the amount): `overpaid`, warning `W-OVERPAYMENT`. The excess
  is real cash already counted. It is never discarded and never applied to another obligation.
- **Unapplied** part of a payment: reported (`unapplied_minor`), never moved.
- **Reversal** (returned cheque): a transaction in the opposite direction, for the full amount,
  on or after the original, at most once. It undoes the original's settlements, so the
  obligation is outstanding again. Partial reversals are rejected (`E-PARTIAL-REVERSAL`).
- **Overdue** (outstanding, dated before `as_of`): no date is invented. An overdue payment with
  no `expected_date` is assumed due on `as_of` (conservative, `W-OVERDUE-PAYMENT-DUE-NOW`). An
  overdue receipt with no `expected_date` is left out of the forecast and reported
  (conservative, `W-OVERDUE-RECEIPT-UNDATED`).
- `cancelled` and `written_off` obligations, and obligations of a `draft` order, are excluded.
- The outstanding totals for receivables and payables (overdue and excluded parts shown
  separately) appear in the reconciliation and the forecast.

## 5. Duplicate prevention

| Code | Meaning |
|---|---|
| `E-DUPLICATE-TRANSACTION`, `E-DUPLICATE-OBLIGATION`, `E-DUPLICATE-ORDER` | Repeated ledger id |
| `E-DUPLICATE-SETTLEMENT` | Repeated settlement id, or the same transaction allocated to the same obligation twice |
| `E-OVERALLOCATED-TRANSACTION` | Allocations exceed the transaction (ledger or linked payments) |
| `E-UNKNOWN-LINK`, `E-UNKNOWN-ORDER` | A link names an id that does not exist |
| `E-CONFLICTING-LINK` | Wrong direction, a reversal used as a settlement, a transaction and obligation of different orders, a linked payment that is both in the opening balance and an event, or a transaction linked as both a receipt and a cost payment |
| `E-DUPLICATE-REVERSAL`, `E-PARTIAL-REVERSAL` | Reversal rules |
| `E-DUPLICATE-SOURCE` | Two baseline events from the same transaction or obligation |
| `E-ORDER-COUNTED-TWICE` | `EngineInput.order_id` also has planned events in the baseline (posted transactions of the order are allowed) |
| `E-LINKED-PAYMENT-NOT-IN-BASELINE` | Money linked as received or paid after `as_of` is not in the baseline |
| `E-DISHONOUR-ALREADY-REVERSED` | An EN-07 dishonour targets a transaction whose return is already posted |
| `E-DISHONOUR-OF-POSTED` | A `not_cleared` dishonour on money already posted |
| `E-CANCELLATION-LEDGER-MISMATCH` | An EN-06 baseline cancellation states different received or paid money from the ledger |

Ledger conflicts appear as `blocked` in the reconciliation. They are a `CompositionError` when
composing, `blocked_data_conflict` in a forecast, and `blocked_data_conflict` in
`analyse`/`evaluate_plan` for the input-level checks (`provenance.py`).

## 6. Multiple-order baseline and proposed orders

`with_business_baseline(engine_input, ledger, order_id=None) -> Composition` builds the
baseline from the reconciled ledger:

- opening cash, plus posted transactions after the opening balance date;
- outstanding receivables and payables, payroll, rent, tax and loan repayments;
- the outstanding commitments of confirmed orders;
- coverage from `ledger.baseline_coverage`.

It sets `as_of`, `opening_balance`, `baseline_events`, `baseline_coverage` and `order_id`, and
adds `source_revisions.ledger_hash` (and `ledger_revision` if given). Draft orders are left out.
Proposing an order that is already confirmed is rejected (`E-ORDER-ALREADY-CONFIRMED`). The
proposed order's events come only from `order`, and validation blocks any planned baseline
event with the same `order_id`.

## 7. Confirmed-order re-evaluation interface

`reevaluation_input(engine_input, ledger, order_id, retain_obligation_ids=None) -> Composition`.
Here `engine_input.order` is the revised order.

1. The order must be `confirmed` or `completed` (`E-NOT-CONFIRMED`). Every transaction of the
   order must be fully allocated (`E-UNALLOCATED-ORDER-TRANSACTION`), so no money is guessed.
2. Its posted transactions stay history (opening balance or `txn:` events).
3. All of its receivable obligations are replaced by the revised payment plan. The money
   received against them becomes `payment_plan.received` (`E-PAYMENT-PLAN-REQUIRED` with legacy
   terms; `E-RECEIVED-MISMATCH` if the caller stated something different).
4. Each cost obligation is replaced by the revised cost with the same id. Its effective
   settlements become `cost.paid`. A revised amount below what was paid is rejected
   (`E-COST-BELOW-PAID`), and an omitted paid cost is rejected (`E-PAID-COST-OMITTED`, profit
   would lose it). An unsettled cost obligation not named by the revision must be listed in
   `retain_obligation_ids`: it then stays in the baseline once, without `order_id`.
   Otherwise the call fails with `E-UNADDRESSED-COMMITMENT`.
5. Result: remaining receipt = net − received − planned advance. Cost cash = amount − paid
   (only the unpaid part moves with an extension, carries a surcharge or is stressed). Profit
   uses the full amounts.

`Composition` returns the composed input, the reconciliation, `replaced_event_ids`,
`retained_event_ids`, `received_minor` and `paid_minor`. No database write, transactional
acceptance or lifecycle change is made.

## 8. Baseline forecast interface (Home and Cash)

`forecast_baseline(ForecastInput) -> BaselineForecast`.

Input:
- required: `ledger`, `reserve_minor`;
- optional: `days` (1 to 366, default 30), `policy` (reserve buffer), `scenarios` (the same
  `Stress` model), baseline-scope `known_dishonours` and `known_cancellations`, and
  `upcoming_limit`.

Output:
- `cash_on_hand_minor`, `reserve_minor`, `available_above_reserve_minor`, buffer figures;
- per scenario, every day's opening, inflow, outflow, intraday trough and closing, plus the
  lowest cash, its date, days below reserve, first breach and maximum gap;
- the Normal-scenario headline figures;
- `upcoming_movements`, with provenance;
- outstanding, overdue and excluded-overdue receivables and payables;
- `coverage`, `outlook`, `claim_status`, `conditions`, `reason_codes`, `issues` and the full
  `reconciliation`;
- `input_hash` and `ledger_hash`.

Simulation: the order evaluator's own functions (`parse_events`, `apply_cancellations`,
`apply_scenario`, `sweep`). `test_forecast_matches_the_order_evaluators_baseline_day_by_day`
checks every trough and close against `analyse`'s baseline series. A day is below the reserve
when its intraday trough is below the reserve.

Claims (P-06, through the last forecast day):

| Coverage | `claim_status` | No breach in the window is reported as |
|---|---|---|
| Confirmed complete | `final` (`qualified` if any warning) | `no_breach_projected` |
| Gap acknowledged | `qualified` | `no_breach_projected` |
| Missing, unverified or incomplete | `withheld` | `no_breach_in_recorded_data` |

A breach is always reported (`reserve_breach_projected` or `below_reserve_now`) and is labelled
as based on the recorded data.

## 9. Revision and freshness

`stamp(engine_input) -> EvaluationStamp` (`calculator_version`, `input_hash`, and a hash per
component):
- `cash_records`
- `order_terms`
- `reserve_and_policy`
- `stress`
- `financing`
- `review`
- `source_revisions`

Every `EngineInput` field belongs to exactly one component, and a test checks this.
`freshness(stamp, current_input)` returns `current`, or `stale` with reasons such as
`CASH_RECORDS_CHANGED`, `ORDER_TERMS_CHANGED`, `RESERVE_OR_POLICY_CHANGED`,
`STRESS_SETTINGS_CHANGED`, `FINANCING_CHANGED`, `SOURCE_REVISION_CHANGED` and
`ENGINE_VERSION_CHANGED`. Settlements and transactions reach the input as baseline events and
linked payments, and the ledger hash is in `source_revisions`, so any ledger change makes the
evaluation stale. `input_hash` is the same value `analyse`, `evaluate_plan` and the stamp
report. Inputs without the new optional fields keep their earlier hash.

**Pantha must enforce freshness atomically.** When accepting or applying a plan, in one
database transaction:

1. lock the order and the business's financial revision rows (`SELECT … FOR UPDATE` or a
   revision column with compare-and-set);
2. rebuild the current `EngineInput` from the locked data;
3. call `freshness(stored_stamp, current_input)`;
4. if stale, reject with the reasons, so the user re-evaluates;
5. check user authorisation and `eligible_to_accept` / `eligible_to_apply` with no blockers;
6. write the decision with the stamp.

The engine never performs these database, concurrency or authorisation steps.

## 10. Cost-overrun exposure (decision 1)

`Cost.overrun_exposure`: `variable`, `fixed` or `unknown`. An explicit value always wins. If it
is absent (`exposure.py`):

| Category | Default | Why |
|---|---|---|
| supplier_payment, labour, freight, subcontract, production | variable | engine-0.2.1 behaviour (production since 0.7.0) |
| existing_inventory | fixed | stock already owned; its cost is known |
| supplier_charge, extension surcharge event | fixed, always | P-08: separately agreed fixed charges; declaring them variable or unknown is rejected |
| other | unknown | category does not say |

Unknown exposure is stressed as variable: it is never treated as risk-free. When a scenario has
a cost-overrun stress and an unpaid unknown cost exists, every verdict on that input carries the
condition `COST_OVERRUN_EXPOSURE_ASSUMED`, which makes a Safe result qualified. Declaring the
cost `fixed` (for example a fixed contractual packaging fee) or `variable` (electricity,
variable transport) removes the assumption. Only the unpaid part of a cost is ever stressed.
`exposure_report(case)` lists each cost's exposure, its basis and whether it is stressed.

## 11. Optimizer audit (decision 2)

The bisection proof in `fit.py` was checked against each listed item:

| Item | Result |
|---|---|
| Same-day advance and remaining payment | Holds: both count from the next day; the sum is non-decreasing |
| Conservative intraday ordering | Holds: independent of the advance |
| Opening balance | Holds: constant |
| Received or partially received payments | Holds on [0, net − received]; the remaining payment is net − received − A. Legacy received status is not applicable |
| Stress-adjusted dates | Holds: D ≤ R is kept whether or not the advance follows the delay; confirmed events never move |
| Remaining-payment haircut | Holds: haircut on the remaining payment only, and x − received(x) is non-decreasing |
| Reserve buffers | Holds: floor independent of the advance |
| Financing | Holds: fixed amounts and dates |
| Coverage-dependent horizons | Holds: one horizon for every amount; coverage gates publication, not feasibility |
| Baseline cancellation and baseline dishonour | Holds: they change baseline events only |
| Cancellation of the order under evaluation, dishonour of an order receipt | Not established: bounded scan |

Changes:
- `MinimumAdvance.result_kind` (`exact_minimum`, `smallest_found_in_scan`, `none`) and
  `received_minor`;
- scanned plan ids are `scanned_advance_<amount>`;
- `Assessment.alternative_source` is `advance_scan` for a scanned amount;
- a feasible amount one unit below a bisected minimum now raises instead of being reported;
- baseline-scope cancellations no longer force the bounded scan. Their bisection result equals
  a dense scan over every amount (`test_baseline_cancellation_keeps_bisection_and_matches_a_dense_scan`).

A bounded scan that finds nothing is `not_found_in_search_space`, never `proven_infeasible`.

## 12. Order fitting: audit and discovery (item 11)

Audit of the existing search (`options.enumerate_strategies`):
- It discovers combinations of advance percentage, supplier extension and offer draw amount.
- It does not vary the advance date or the remaining-payment date.
- It does not add supplier charges.
- It keeps hypothetical financing fixed.

`evaluate_plan` evaluates a stated combination; it does not discover one.

`recommend_plans(engine_input, PlanAlternatives) -> Discovery` evaluates the cartesian product
of the supplied alternatives:
- customer: saved terms, plus permitted advance dates and remaining terms;
- supplier: no change, plus `SupplierOption`s (extension, dates, explicit charges, `agreed`);
- financing: none, plus `FinancingOption`s (offer draw or hypothetical terms).

For each combination it solves the exact minimum advance when the advance is negotiable. That
is the default whenever the search space has an advance lever. Otherwise it evaluates the saved
advance.

Ranking, among financially eligible plans only:
1. fewest acceptance blockers;
2. fewest required changes;
3. highest net profit;
4. smallest advance;
5. highest resilience;
6. combination id.

Limits: `max_combinations` (default 32, at most 256); combinations beyond it are reported as not
evaluated. Optimality is `proven_within_supplied_alternatives` only when every combination was
evaluated and every advance is exact. `none_found_complete` requires every combination to be
proven infeasible or evaluated as not safe; anything else is `none_found_incomplete`. Invalid
combinations are recorded with their error code. Nothing is invented: no unlisted date, no
supplier agreement, no financing.

Not wired into `analyse`. The analyse alternative is unchanged (exact minimum advance, then the
grid). Using `recommend_plans` in the product is an integration decision (section 17).

## 13. Cancellation (EN-06) and cheque dishonour (EN-07) interactions

| Interaction | Behaviour |
|---|---|
| Event identity | Cancellations and dishonours target `obl:`/`txn:` ids; unknown targets are not applicable (analyse) or `E-UNKNOWN-TARGET` (forecast) |
| Partial settlement | The cancelled or dishonoured receipt is the outstanding balance only; the settled part is untouched (tested) |
| Received advances and historical cash | `received_before_as_of` and `paid_before_as_of` must equal the ledger's money for that order (`E-CANCELLATION-LEDGER-MISMATCH`); refunds are capped by it; it is not cash again |
| Reversed receipts | A posted return cannot also be an EN-07 reversal (`E-DISHONOUR-ALREADY-REVERSED`); posted money cannot be `not_cleared` (`E-DISHONOUR-OF-POSTED`) |
| Outstanding obligations | A reversal makes the obligation outstanding again; an overdue one with no date follows the overdue rule |
| Cheque recovery, refunds, supplier charges | Unchanged EN-06/EN-07 events with their own ids; supplier surcharges share their cost's cancellation status (engine-0.7.0) |
| Coverage | Unchanged: every dishonour and cancellation date is required coverage |
| Monotonicity | Order-receipt dishonour and order cancellation: bounded scan; baseline ones: bisection |

## 14. Numerical reference examples (all in the tests)

1. **Partial settlement** (`test_partial_settlement_in_opening_cash_is_not_a_future_inflow`):
   owed 500,000; 150,000 received before the balance date. Cash on hand 1,000,000 (unchanged);
   one future inflow of 350,000.
2. **Multiple payments**: 100,000 + 120,000 (history) + 80,000 (day 1, an event) against
   500,000. Outstanding 200,000, plus the 80,000 event.
3. **Overpayment**: 130,000 settled against 100,000. Overpaid 30,000; the other obligation stays
   at 60,000.
4. **Reversal**: 200,000 received in opening cash, returned on day 2. Outflow event 200,000;
   receivable outstanding 200,000 again.
5. **Re-evaluation** (`test_reevaluation_after_partial_settlement_replaces_only_unsettled_events`):
   - order 500,000, 150,000 received; supplier 200,000 with 50,000 posted on day 1;
   - revised: remaining payment on day 30, supplier on day 10;
   - order events: 150,000 out on day 10, 350,000 in on day 30; profit 300,000;
   - final balance 200,000 − 50,000 − 30,000 − 150,000 + 350,000.
6. **Cost exposure**: 10 % overrun on 1,000 gives 1,100 (variable or unknown) and 1,000
   (fixed). Paid 400 of 1,000: 660 stressed, 600 normal, profit on 1,000. Extension 5 days at
   5 % after 600 paid: 400 plus a 20 surcharge on day 6.
7. **30-day forecast** (`test_thirty_day_overview`):
   - cash 100,000, reserve 20,000;
   - day 10: payroll 90,000 before a receipt of 50,000, so trough 5,000, close 55,000;
   - one day below the reserve, maximum gap 15,000.
8. **Same day**: 150,000 out and 500,000 in on day 1, from 100,000. Trough −50,000, close
   450,000.
9. **Discovery**:
   - cost 600 on day 1, opening 100: advance on day 0 must be at least 500;
   - an agreed extension needs no advance but a 6 surcharge (profit 394 < 400);
   - a proposed extension carries a blocker;
   - the advance plan ranks first.

## 15. Intentional financial behaviour changes

1. **Costs of category `other` are now stressed by a cost overrun** unless declared `fixed`
   (previously never stressed). They carry `COST_OVERRUN_EXPOSURE_ASSUMED`. No reference fixture
   has an `other` order cost. Pantha's mapper sends only `supplier_payment`, so current
   production inputs are unaffected.
2. **Declared exposure overrides the category**: a `supplier_payment` declared `fixed` is no
   longer stressed, and an `other` cost declared `variable` is.
3. **Paid parts of costs** (`Cost.paid`) are not cash events, not moved, not surcharged and not
   stressed. Profit is unchanged.
4. **Linked received payments** reduce the remaining receipt and disable the advance-percentage
   grid for that order (the exact minimum advance still applies).
5. **Baseline-scope cancellations** now use the proven bisection instead of the bounded scan
   (same or smaller, proven minimum).
6. **Labels**: `scanned_advance_<amount>` plan ids, `advance_scan` source, `result_kind`.
7. `calculator_version` is `engine-0.8.0`.

No reference fixture, golden output or input hash changed; legacy equivalence is still 26/26.

## 16. Checks (run 2026-12-03 and 2026-12-04, Windows, Python 3.12, backend `.venv`)

| Check | Result |
|---|---|
| `ruff check orderfit_mobile/engine tests/engine tests/agent` | passes |
| `pytest tests/engine` | **457 passed** (353 earlier tests unchanged except three version strings, plus 104 new) |
| `pytest tests/agent` | 125 passed, 12 failed: the known P-06 integration dependency in `test_whatif_engine.py` (the mapper sends no coverage statement; `EvaluationNonVerdictError`) |
| `pytest` (whole backend) | 642 passed, 59 skipped (Docker PostgreSQL, `ORDERFIT_MOBILE_TEST_DOCKER` unset), 15 failed: the same 12, plus 3 in `test_engine_compute.py`, identical to Phase 2 |
| Simulated integration (scratch plugin forcing confirmed coverage in the mapper; **not** a real integration) | `test_whatif_engine.py` + `test_engine_compute.py`: 34/34 pass |
| `check_legacy_equivalence.py` | 26/26 identical |
| Not run | Docker PostgreSQL tests, any deployed or hosted environment |

New test files:
- `test_cost_exposure.py` (19)
- `test_ledger.py` (29)
- `test_business_baseline.py` (22)
- `test_forecast.py` (11)
- `test_revision.py` (6)
- `test_discovery.py` (14)
- `test_phase3_performance.py` (3)

Performance (`pytest -s tests/engine/test_phase3_performance.py`, this machine):

| Workload | Time |
|---|---|
| Reconcile 6,300 transactions, 1,500 obligations, 500 settlements | 0.08 s |
| 30-day forecast on that ledger | 0.10 s |
| 366-day forecast, three scenarios | 0.15 s |
| Compose a proposed order onto it (1,800 baseline events) | 0.10 s |
| `analyse` on that composed input | 0.22 s |
| `recommend_plans`, 9 combinations, 240-event business | 0.19 s |
| engine-0.7.0 worst cases (unchanged) | `minimum_advance` about 0.7 s, `analyse` about 1.1 s |

## 17. Integration instructions

### Pantha (backend)

1. Build a `BusinessLedger` from validated records:
   - `opening` from the reconciled bank balance, with its exact `balance_date` (end of day);
   - posted transactions (the bank statement and cash book, not forecasts) with stable ids,
     `order_id` where known and `reverses_transaction_id` for returns;
   - obligations: receivables, payables, payroll, rent, tax, loan installments, and confirmed
     orders' planned receipts and costs, with `order_id`;
   - settlements: explicit allocations;
   - order records with status;
   - `baseline_coverage` as stated by the owner.
2. **Reconciliation requirements** (belong to the backend):
   - allocate every order transaction;
   - resolve overpayments (refund or allocate) and unapplied cash;
   - give overdue items an `expected_date`;
   - never send a cheque return both as a ledger reversal and as a `known_dishonour`;
   - send the ledger's received and paid money in EN-06 baseline cancellations.
3. The current mapper adds `cash_postings` as baseline events dated by `effective_date` with no
   link to opening cash. Replace this with the ledger, so posted cash is placed by date and
   counted once.
4. Proposed order: `with_business_baseline(input, ledger, order_id)`, then `analyse` or
   `evaluate_plan`. Confirmed order change: `reevaluation_input(revised_input, ledger, order_id,
   retain_obligation_ids)`. Catch `CompositionError` and show its `code` and `message`.
5. Store `stamp(engine_input)` with every evaluation, and enforce freshness atomically as in
   section 9.
6. Set `Cost.overrun_exposure` from the owner's answer for non-standard costs; otherwise
   `other` costs are stressed with a condition.
7. P-06 is still a blocker: the mapper must send `baseline_coverage`.
8. `recommend_plans` is available for a "find a plan" action. Send only alternatives the user or
   policy permits.

### Tayeb (mobile)

- Home and Cash:
  - use `forecast_baseline` through Pantha's API;
  - show `claim_status` and `outlook` exactly. `no_breach_in_recorded_data` must not be shown as
    "healthy";
  - show `conditions` and the overdue or excluded receivables.
- Show the intraday trough (`trough_minor`) as the day's low point, with the closing balance.
- Show `COST_OVERRUN_EXPOSURE_ASSUMED` as a question to the owner: "Can this cost increase?".
- A plan with id `scanned_advance_…` or `result_kind = smallest_found_in_scan` must not be
  called the minimum.

### Sazid (deployment)

No configuration change. No new dependency (the engine still imports only the standard library
and pydantic; the boundary test passes).

## 18. Changed files

New engine modules:
- `exposure.py`
- `provenance.py`
- `ledger.py`
- `compose.py`
- `forecast.py`
- `revision.py`
- `discover.py`

Modified engine modules:
- `models.py`: `EventOrigin`, `LinkedPayment`, `Cost.overrun_exposure` and `paid`,
  `PaymentPlan.received`, `EventInput` provenance, `EngineInput.order_id` and
  `source_revisions`, `MinimumAdvance.result_kind` and `received_minor`,
  `Assessment.alternative_source`
- `events.py`: unpaid cost part, resolved exposure
- `stress.py`: `stressed_ids`
- `terms.py`: `received_total`, remaining payment, levers
- `validation.py`: provenance checks, remaining payment
- `coverage.py`: `assess_through`
- `fit.py`: audit, received money, labels, scan scope
- `status.py`: conditions, alternative source
- `analyse.py`: version, shared hash helper
- `__init__.py`: exports

Tests:
- new: `test_cost_exposure.py`, `test_ledger.py`, `test_business_baseline.py`,
  `test_forecast.py`, `test_revision.py`, `test_discovery.py`, `test_phase3_performance.py`;
- modified: `check_legacy_equivalence.py` (strips the new optional fields);
- version strings only: `test_cancellation.py`, `test_dishonour.py`, `test_payment_plan.py`.

Docs:
- new: this file;
- modified: `ENGINE-MIGRATION.md`, `FINANCIAL-METHODOLOGY.md` (pointer).

## 19. Production release blockers

1. P-06 mapper integration (`baseline_coverage`), unchanged from Phase 2. Fifteen backend tests
   depend on it.
2. Ledger integration (section 17, step 1). Until it is done, production keeps the mapper's
   `cash_postings` behaviour, which can double count posted cash.
3. Atomic freshness enforcement at acceptance (section 9).
4. Mobile display rules for withheld or qualified forecast claims and scanned advances.
5. Docker PostgreSQL tests and a deployed environment are not verified here.

## 20. Remaining work inventory

- Partial reversals, multi-currency ledgers and bank-clearing lags are not supported.
- `recommend_plans` is not used by `analyse`, so the product's automatic alternative is still
  the exact advance and then the grid. Wiring it in, and choosing its default alternatives, is a
  product decision.
- Discovery does not search continuous date ranges or invent supplier or financing terms, by
  design. Its optimality is limited to the supplied finite set.
- Monotonicity under order-scope cancellation and order-receipt dishonour remains unproven
  (bounded scan).
- A payment plan with several future customer installments (beyond one planned advance and one
  remaining payment) is not representable yet.
- AI v2 has not started and waits for review of this report.
