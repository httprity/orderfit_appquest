# engine-0.7.0 handoff: exact, policy-aware order fitting

Status (2026-12-03): implemented on `dev/financial-ai` in the working tree, **not committed,
not merged, not released**. Builds on P-06 (`engine-0.5.0`) and
[engine-0.6.0](ENGINE-0.6.0-HANDOFF.md), both still uncommitted and both release prerequisites.

Owner: Samprity (financial engine and AI). Readers: Pantha (backend), Tayeb (mobile),
Sazid (deployment). Phase 2 of the approved product-driven engine plan (decisions Q1–Q15).

## 1. Phase 1 assumptions reviewed

| Assumption | Finding | Action |
|---|---|---|
| A received advance is left out of projected receipts only when it is in the opening cash | The engine cannot check this: nothing links the advance to a ledger entry. | Every verdict on such an input now carries the condition `RECEIVED_ADVANCE_IN_OPENING_BALANCE` (Safe becomes qualified). Removing the condition needs Phase 3 event provenance (a ledger reference) and Pantha's mapping of actual receipts. |
| Missing costs keep known findings without an unqualified verdict | Confirmed for `analyse` and `evaluate_plan`. | The minimum advance is also reported as a lower bound (`minimum_is_lower_bound`). |
| Legacy automatic discounts cannot reach the explicit path | Confirmed: a payment plan rejects the discount fields; `evaluate_plan` raises `E-IMPLICIT-DISCOUNT`. | The minimum advance is `not_applicable` (`IMPLICIT_ADVANCE_DISCOUNT`) for such inputs. **Today Pantha's mapper sends a 50 bps-per-10 % discount on every order, so no production input gets an exact minimum advance until the mapper changes.** |
| Risk, policy, completeness and eligibility stay separate | Confirmed. | A new layer separates *acceptance* from financial eligibility: `requires`, `acceptance_blockers`, `eligible_to_accept` (unagreed supplier terms, unconfirmed funding). |
| An existing reserve shortfall never gives an unconditional Safe | Safe was qualified, but an **Adjust** alternative with an existing shortfall was not. | Fixed: Adjust is qualified with `PRE_EXISTING_RESERVE_SHORTFALL` too. |
| (found in review) | `production` costs (added in 0.6.0) were not stressed by a cost overrun. | Fixed: production costs are now overrun like supplier, labour, freight and subcontract costs. |

## 2. What is new

| Feature | Entry point |
|---|---|
| Exact minimum advance | `minimum_advance(engine_input, adjustments=None, advance_date=None) -> MinimumAdvance`, and `Result.assessment.minimum_advance` when the current plan is not Safe |
| Policy-aware recommendations | `Result.assessment.alternative` prefers the in-policy exact minimum advance (`alternative_source`) |
| Supplier adjustments | `PlanAdjustments.cost_dates`, `cost_schedule` (installments), `supplier_charges`, `supplier_extension`, `supplier_agreed` |
| P-08 | An extension surcharge is its own `supplier_surcharge` event; overrun never inflates it |
| Hypothetical financing | `PlanAdjustments.hypothetical_financing` or `EngineInput.hypothetical_financing` |
| Combined plans | Any combination of the above in one `PlanAdjustments`, through the one pipeline |
| Exact cash schedule | `PlanAssessment.cash_schedule[]` now has `source_id` and `basis` |
| Acceptance | `PlanAssessment.requires`, `acceptance_blockers`, `eligible_to_accept`; `Extension.agreed`, `FinancingOffer.funding_confirmed` |

## 3. Financial business rules

### Minimum advance

- Solved for the owner's target scenario (default Downside) and every scenario below it.
- Every other saved term and date stays: the remaining payment date or rule, the discount, costs,
  supplier dates, financing.
- The advance date is, in order: the requested date; the saved advance date; the order date +
  `deposit_lead_days` from the input. The source is reported (`advance_date_source`). With none of
  these, the result is `review` / `E-MISSING-ADVANCE-DATE`.
- The amount is exact, in minor units; the grid percentages do not limit it.
- `display_bps` is the percentage rounded **up** to 0.01 %, so that the percentage applied with
  the half-up rule (`display_bps_amount_minor`) is never below the amount. The amount is
  authoritative.
- There is no buffer unless `policy.reserve_buffer_minor` is set, and no discount.
- Policy:
  - `policy_minimum` additionally meets the buffer.
  - It is within `policy.max_advance_bps`: an amount is allowed when `amount × 10 000 ≤ max × net`
    (`policy_limit_minor` = ⌊max × net / 10 000⌋).
  - Rules the advance cannot change (`MIN_ORDER_PROFIT`, `MAX_FINANCING_COST`,
    `MAX_SUPPLIER_EXTENSION`) are listed in `policy_blockers`.
- Status meanings:

  | Status | Meaning |
  |---|---|
  | `feasible_within_policy` | `policy_minimum` exists and is within every policy |
  | `feasible_outside_policy` | Only `financial_minimum` exists; `policy_blockers` says why |
  | `proven_infeasible` | Monotone, and a 100 % advance fails: no advance alone works |
  | `not_found_in_search_space` | Not monotone, and none of the 101 scanned amounts works; not proven |
  | `not_applicable` | `ADVANCE_ALREADY_RECEIVED`, `IMPLICIT_ADVANCE_DISCOUNT`, `UNKNOWN_REMAINING_ANCHOR` |
  | `review` | A date conflict or invalid input, e.g. `E-ADVANCE-AFTER-REMAINING` when the advance date is after the remaining payment |

- In `analyse`, the minimum advance becomes the alternative only when the search space offers an
  advance (`deposit_pcts` contains a value above 0). Otherwise it is reported with reason
  `ADVANCE_NOT_IN_SEARCH_SPACE`, as information about what would have to change.

### Recommendations

1. The in-policy exact minimum advance, which only changes the customer's advance.
2. Otherwise search plans in the owner's priority order. Plans with no acceptance blocker (no
   unagreed extension, no unconfirmed funding) come before plans with one.
3. An alternative that needs unagreed supplier terms or unconfirmed funding is still Adjust,
   but qualified. The blocker is listed in `conditions`, and `alternative.eligible_to_accept` is
   false. It is never presented as a guaranteed solution.

`assessment.alternative` can differ from the legacy `recommended` strategy. That field and the
legacy `decision` are unchanged.

### Supplier adjustments

| Adjustment | Rule |
|---|---|
| `cost_dates` | Earlier needs no agreement; later needs `SUPPLIER_AGREEMENT`. |
| `cost_schedule` | Installments must add up to the cost exactly (`E-SCHEDULE-MISMATCH`); a missing amount cannot be scheduled (`E-MISSING-COST`). Lines are `id#k` with `source_id = id`. |
| `supplier_charges` | Fixed costs of kind `supplier_charge`: included in profit, never overrun. |
| `supplier_extension` | The search rule: deferrable costs move by `days`, with a separate `surcharge_bps` charge event. |
| Agreement | `supplier_agreed: true` (or `Extension.agreed`) removes the `SUPPLIER_AGREEMENT_NOT_CONFIRMED` blocker. |

- Ambiguous input is refused: one cost with a date and a schedule, or a deferrable cost with its
  own date plus an extension, gives `E-AMBIGUOUS-SUPPLIER-DATE`. A charge whose id is already
  used gives `E-DUPLICATE-ID`. Unknown ids give `E-UNKNOWN-COST`.
- Settled and partially settled obligations: inputs carry no settlement information yet, so a
  payment dated before `as_of` is a data conflict (`E-DATE-IN-PAST`), never a silent settlement.
  This needs Phase 3.

### P-08 (completed)

The agreed extension surcharge is a separate fixed payable on the deferred cost's date. A
cost-overrun stress applies only to supplier, labour, freight, subcontract and production costs.
It never applies to surcharges, explicit supplier charges, existing inventory or `other`.

Hand example: a 20 cost extended 3 days at 5 % gives events 20 + 1. With a 10 % overrun they
become 22 + 1; before, the merged 21 became 23.

In an order cancellation, the surcharge takes its cost's status.

### Hypothetical financing

| Term | Rule |
|---|---|
| Inputs | Principal, disbursement date, repayment date (after disbursement), and a fee as `fee_minor` or `fee_bps` (half-up) |
| Fee timing | `deducted_at_disbursement` (net disbursement = principal − fee; the fee must be below the principal), `paid_at_disbursement` or `paid_at_repayment` |
| Interest | `none`; `flat_amount`; or `simple_act_365`, which is principal × rate × days / (10 000 × 365), rounded half-up once |
| Reported | `net_disbursement_minor`, `financing_fee_minor`, `financing_interest_minor`, `total_repayment_minor` and the dates; the profit impact is `financing_cost_minor` and `net_profit_minor` |
| Horizon | Always includes the repayment date |
| Combination | Not combined with the offer search or a second financing (`E-FINANCING-CONFLICT`) |
| Funding | `funding_status: hypothetical` (the default) gives `FUNDING_CONFIRMATION` / `FUNDING_NOT_CONFIRMED`: the plan can be financially feasible but not eligible to accept. Only `confirmed` removes the blocker. |

Input offers work the same way through `FinancingOffer.funding_confirmed`. There are no loan
applications, EMI, lender integration, approval or automatic availability.

### Exact cash schedule

- Each `cash_schedule` event carries:
  - `id`, `date`, `amount_minor`, `direction`, `kind` and `certainty`;
  - `provenance` (`order_plan` / `financing`);
  - `source_id` (`payment_plan.advance`, `payment_plan.remaining`, `strategy.advance`,
    `order.terms`, a cost id, an offer id or the hypothetical financing id);
  - `basis` (`saved_terms`, `plan_change`, `financing_terms`, `hypothetical_financing`).
- Opening balance + baseline events + this schedule reproduces the plan's daily trough and close
  exactly. This is tested independently of the engine's sweep.
- Each `PlanCost` carries `source_id` and `saved_date`.

## 4. Algorithm and correctness

`fit.py` solves for the advance A ∈ [0, net] in minor units. Every candidate amount is
evaluated by the one pipeline (`evaluate`); nothing re-implements a formula.

**Monotonicity.** In each scenario the order adds an advance event A on day D and a remaining
event net − A on day R, with D ≤ R. This holds for three reasons:
- an advance after the remaining payment is a data conflict;
- the customer delay moves the remaining payment, and the advance too when it follows the delay;
- validation runs before solving.

The trough on day t counts receipts from the day after they arrive:

```text
trough_t(A) = C_t + A·[D < t] + received(net − A)·[R < t]
received(x) = x − round_half_up(x·haircut)        (the haircut never applies to the advance)
```

- For D < t ≤ R the trough increases with A.
- For t > R it is A + received(net − A). This never decreases, because x − received(x) never
  decreases in x.
- Before D the trough does not depend on A.
- Zero-amount events are dropped, which changes nothing.
- The floors (min(reserve, baseline trough), and the buffer floor) do not depend on A.

So "feasible in every target scenario" and "within the buffer" are monotone in A. Profit,
financing cost and extension rules do not depend on A on an explicit plan, because no discount
is derived from the advance.

**Where it does not hold.** A dishonour targeting an order receipt breaks monotonicity: removing
the advance makes a larger advance worse. Monotonicity is also not established for cancellations,
because refunds can depend on the advance received. In those cases the method is `bounded_scan`
over the 101 whole-percentage amounts. The smallest feasible amount is reported with
`proven_minimum: false`; if none works, the status is `not_found_in_search_space`.

**Search.**
1. A = 0 feasible → minimum 0.
2. A = net infeasible → `proven_infeasible`.
3. Otherwise bisect on [1, net]. Then, for the buffer, bisect on [financial minimum, net].
4. Steps: ⌈log₂ net⌉ + 2 evaluations (plus a buffer search when a buffer is set). The baseline
   series cache is shared across amounts, which is valid because the baseline does not depend
   on the order.

**Verification.** The minimum and one minor unit below it are re-evaluated with fresh caches and
the variant's own complete horizon. `proven_minimum` is true only when the minimum reproduces and
the amount one unit below fails.

**Equivalence.** `evaluate_plan` with the found amount gives identical scenarios, terms, schedule
and profit (tested).

## 5. Independent numerical examples (all in `test_order_fitting.py`)

| Case | Hand calculation | Engine |
|---|---|---|
| MA1: opening 10, cost 20 day 1, order 100 on day 2, advance day 0 | 10 + A − 20 ≥ 0 → A = 10; 9 fails | 10 (10.00 %), proven |
| Non-round: opening 100, cost 517, order 1003 | A = 417 = 41.575…%; shown 41.58 %, which gives 417 | 417, display 4158 bps |
| Downside overrun 10 % | cost 22 → A = 12 | 12 |
| Haircut 50 % on the remaining payment, extra 70 cost day 3 | 20 − round(0.5·(100 − A)) ≥ 0 → A = 60; at 59 the haircut on 41 is 21 | 60, 59 fails |
| Advance follows a 5-day delay | the day-1 cost precedes any advance | `proven_infeasible` |
| Buffer 3 | floor min(3, 10) = 3 → A = 13 | financial 10, policy 13 |
| Max advance 0 / 5 % / 10 % | limit 0 / 5 / 10 against a requirement of 10 | outside / outside / within |
| Reserve 50, opening 40 | floor 40 → A = 20 | 20, qualified Adjust |
| Deducted fee: 15 principal, 5 fee | 10 arrives day 0; profit 80 − 5 | net disbursement 10, profit 75 |
| ACT/365: 365 000 at 10 % for 73 days; 1 000 at 12.34 % for 30 days | 7 300; 10.142 → 10 | 7 300; 10 |
| Repayment of 15 on the receipt day | 10 + 15 − 20 − 15 = −10 | not safe; safe one day later |
| Combined plan (advance, remaining date, installments, charge, financing) | lowest 10, final 84, profit 74 | identical |

## 6. Effect on the reference cases (assessment only; legacy outputs unchanged)

| Case | engine-0.6.0 alternative | engine-0.7.0 |
|---|---|---|
| OF-04, OF-10 | dep20 | exact advance 340 000.00 (14.17 %) |
| OF-05 | ext30 / dep grid | exact advance 570 000.00 (23.75 %) |
| OF-12 | dep30 | exact advance 300 000.00 (25.00 %), qualified (existing shortfall) |
| OF-13 | dep50 | exact advance 300 000.00 (42.86 %) |
| PX-01 | dep50 | exact advance 12 500.00 (41.67 %) |
| RINA | dep10 + loan | exact advance 9 000.00 (30.00 %): no unconfirmed financing needed |
| OF-06, OF-11 | unchanged | minimum advance reported only (`ADVANCE_NOT_IN_SEARCH_SPACE`) |
| OF-09 | unchanged | `proven_infeasible` |
| OF-03 | unchanged | `review` / `E-ADVANCE-AFTER-REMAINING` (order date + 7 days is after the remaining payment) |
| OF-02, OF-07A/B, DEMO-REPLY | unchanged | `not_applicable` (`IMPLICIT_ADVANCE_DISCOUNT`) |

There is no change to any golden or to the legacy comparison: no reference case has an extension
surcharge or a production cost, so P-08 and the production overrun change no committed figure.
One unit test now expects the surcharge as its own event (`test_independent.py`). Two Phase 1
tests now expect the exact minimum advance (10) instead of the 50 % grid point
(`test_payment_plan.py`).

## 7. Checks (run 2026-12-03, Windows, Python 3.12, `uv --locked`)

| Check | Result |
|---|---|
| `uv run --locked ruff check .` | All checks passed |
| `pytest tests/engine` | 353 passed (241 existing, 61 Phase 1, 51 Phase 2) |
| Full `uv run --locked pytest -q` | 538 passed, 59 skipped (Docker PostgreSQL; `ORDERFIT_MOBILE_TEST_DOCKER` unset), 15 failed: the known P-06 integration dependency |
| The 15, with the P-06 coverage mapping simulated in a scratch plugin only (no production change) | 46 of 46 passed |
| `check_legacy_equivalence.py` | 26 of 26 identical apart from the version, null fields, the P-06 gate and the assessment |
| Performance | Minimum advance on a 9 × 10¹³-minor-unit order with 1 500 baseline events, 3 scenarios: about 0.7 s, ≤ 51 evaluations, proven; the full `analyse` of that case about 1.1 s |

Not run: database, API, mobile, deployment. Prototype-parity tests are not part of this phase
(Phase 5, kept separate).

## 8. Integration requirements

### Pantha (backend)

1. Prerequisites from 0.5.0 and 0.6.0: the coverage statement, explicit payment terms,
   missing versus zero costs, the policy, and persisting the assessment.
2. **Remove the automatic 50 bps-per-10 % discount** from `_to_engine_input`. Until then every
   order is `IMPLICIT_ADVANCE_DISCOUNT` and gets no exact minimum advance.
3. Map supplier agreement and funding: `Extension.agreed` for supplier-agreed extensions and
   `FinancingOffer.funding_confirmed` for confirmed funds. Both are absent by default, which
   means not agreed / not confirmed.
4. Endpoints for exact plans (`evaluate_plan`) and the minimum advance (`minimum_advance`).
   Map `PlanInputError.code` to 422 field errors. Persist the evaluated input hash
   (`input_hash`) with the plan.
5. **Accepted schedule.** When a plan is accepted, persist `plan.cash_schedule` as the order's
   planned obligations and receipts. Store `source_id`, `basis`, `kind` and `provenance`, plus the
   evaluation's `input_hash`, as the link to the engine result. A re-evaluation replaces the
   planned flows (Q8). Received or paid flows come from actual events, never from the schedule.
   Phase 3 adds event identity so this stays exact after settlement.
6. Never treat `eligible_to_accept` as permission. Authorisation, the current revision and
   stale-input checks stay in the backend.

### Tayeb (mobile)

- Show `minimum_advance.financial_minimum` and `policy_minimum` as amounts. Show `display_bps`
  as the percentage, and never recompute it.
- When the alternative is qualified, show its `conditions` (agreement or funding needed).
  Show the status and reason when the minimum is outside policy, proven infeasible or not
  applicable.
- Show financing as hypothetical unless `funding_status` is `confirmed`.

### Sazid (deployment)

- No new infrastructure or settings. Release only together with Pantha's mapping changes.

## 9. Limitations

- Settlement, partial settlement, duplicate detection and ledger confirmation of a received
  advance need Phase 3 event provenance.
- With a dishonoured order receipt or a cancellation in a scenario, the minimum advance is
  scanned on whole percentages and not proven minimal.
- The minimum advance holds every other term fixed. It does not search combinations (for example
  advance plus extension); combined plans are evaluated exactly when stated.
- `other` costs are not stressed by a cost overrun (decision recorded here; confirm with the
  owner if `other` should include variable costs).
