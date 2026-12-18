# engine-0.6.0 handoff: explicit payment terms, separated status and exact-plan evaluation

Status (2026-12-03): implemented on `dev/financial-ai` in the working tree, **not committed,
not merged, not released**. It builds on the uncommitted P-06 work (`engine-0.5.0`, see the
[P-06 handoff](../../appquest/P-06-COVERAGE-HANDOFF.md)), which is still a release prerequisite.

Owner: Samprity (financial engine and AI). Readers: Pantha (backend), Tayeb (mobile),
Sazid (deployment).

This is Phase 1 of the approved product-driven engine plan (decisions Q1–Q15). Phase 2
(`engine-0.7.0`) adds the exact minimum advance, policy-aware recommendations, supplier
adjustments, combined changes and hypothetical financing.

## 1. What changed

### Inputs (all optional; a legacy input is unchanged)

| Input | Meaning |
|---|---|
| `order.payment_plan` | Explicit customer terms, instead of the legacy `order.terms`. Exactly one of the two is required. |
| `payment_plan.advance` | `amount_minor` **or** `bps` (a percentage with up to two decimals: 12.5 % = 1250), plus `date` and `status` (`planned` or `received`). A non-zero advance needs a date. |
| `payment_plan.remaining` | `date`, **or** `anchor` (`order`, `invoice`, `delivery`) and `days`. "On delivery" is `delivery` + 0 days. Never both forms, never days without an anchor. |
| `payment_plan.discount_minor` | An agreed discount amount only. A payment plan rejects the legacy advance-linked discount fields. |
| `order.costs[].amount` | May be `null`: **missing**, which is not the same as `0` (known to be zero). |
| `order.costs[].kind` | Adds `production` and `other`. |
| `scenarios.<name>.source` | Where the stress assumptions come from. Reported, never used in a calculation. |
| `policy.max_advance_bps` | Business limit on the advance. `null` = no limit; `0` = an explicit 0 % limit. |
| `policy.reserve_buffer_minor` | Optional extra cash kept above the reserve. There is no default buffer. |

### Outputs

- `Result.assessment` (new): the separated status of an `analyse` run. See section 3.
- `evaluate_plan(engine_input, adjustments=None) -> PlanEvaluation` (new public entry point):
  evaluates one exact plan without a search. See section 4.
- `calculator_version` = `engine-0.6.0`. The legacy `decision`, `recommended`, `catalogue` and
  `diagnostics` are unchanged for every legacy input.

## 2. Financial rules implemented

| Rule (decision) | Implementation |
|---|---|
| Advance amount (Q5) | A percentage becomes `round_half_up(net × bps / 10 000)` with the engine's single `apply_bps` rule. An amount is used exactly. Remaining = net − advance, exactly; the two always add up to the net value. |
| Zero amounts (Q5) | A 0 advance creates no advance event; a 100 % advance creates no remaining event. A zero or missing cost creates no cost event. |
| Received advance (Q6, Q8) | Already in the opening balance: it counts towards the order value and profit, adds no cash event, and cannot be renegotiated (the advance grid shrinks to `[0]`). |
| Explicit dates (Q6) | No date is assumed. A missing anchor date is `needs_input`. A planned advance before `as_of`, a received advance after `as_of`, an advance after the remaining payment or after delivery, and a remaining payment before `as_of` are data conflicts (`E-DATE-IN-PAST`, `E-ADVANCE-RECEIVED-IN-FUTURE`, `E-ADVANCE-AFTER-REMAINING`, `E-ADVANCE-AFTER-DELIVERY`). |
| Advance lever (Q6) | A search lever `deposit_pct` replaces the saved advance on the saved advance date (or order date + `deposit_lead_days` when the plan has none). |
| No automatic discount (Q7) | A payment plan takes only `discount_minor`. Legacy inputs keep their legacy behaviour so goldens stay comparable. |
| Missing costs (Q2) | A missing incremental cost withholds the verdict (`needs_input`, `E-MISSING-COST` first) and is listed in `missing_inputs`. The figures are calculated without it, so a shortfall they show is a lower bound (`shortfall_is_lower_bound`). |
| Scenarios (Q1) | Normal, Downside and Severe are returned separately with their stress values and source. Downside stays the default target scenario. |
| Reserve, buffer, headroom (Q3) | `headroom_minor` is exact (0 headroom = protected). `reserve_protected` is absolute; `order_feasible` keeps the baseline-relative rule. A buffer is reported as `headroom_above_buffer_minor` and checked baseline-relative, like the reserve. |
| Policies (Q4) | `MAX_ADVANCE` (compared exactly: `advance × 10 000 > max_bps × net`), `RESERVE_BUFFER`, `MIN_ORDER_PROFIT`, `MAX_FINANCING_COST`, `MAX_SUPPLIER_EXTENSION`. Terms outside a policy are simulated and reported, never eligible. |

## 3. `Result.assessment`

| Field | Values |
|---|---|
| `product_state` | `Safe`, `Adjust`, `Review`, `Unsafe` |
| `state_reason` | `current_plan_safe`, `feasible_alternative_in_policy`, `missing_input`, `coverage_withheld`, `unresolved_input`, `data_conflict`, `unsupported`, `analysis_limit`, `financially_unsafe_no_alternative`, `policy_prohibited_no_alternative`, `solution_outside_policy`, `alternative_below_target` |
| `evaluation_status` | `verdict`, `withheld`, `needs_input`, `blocked_data_conflict`, `unsupported`, `analysis_limit` |
| `data_completeness`, `missing_inputs` | `complete` / `incomplete`; e.g. `["cost:freight"]` |
| `coverage_status` | P-06 status |
| `current_plan_issue` | `none`, `financially_unsafe`, `below_target`, `policy_prohibited` |
| `alternatives_status` | `not_needed`, `in_policy_found`, `outside_policy_only`, `below_target_only`, `none_found`, `not_searched` |
| `qualified`, `conditions` | e.g. `PRE_EXISTING_RESERVE_SHORTFALL`, `COVERAGE_GAP_ACKNOWLEDGED` |
| `known_shortfall`, `shortfall_is_lower_bound` | A shortfall already established stays visible when the verdict is withheld |
| `eligible_to_apply`, `eligibility_reasons` | Financial eligibility only, e.g. `FINANCIALLY_INFEASIBLE`, `POLICY_MAX_ADVANCE`, `DATA_INCOMPLETE`, `COVERAGE_WITHHELD`, `EVALUATION_NOT_FINAL` |
| `current_plan`, `alternative` | `PlanAssessment`: exact terms, every scenario, profit, policy violations, eligibility and the dated cash schedule (`provenance` `order_plan` / `financing`) |
| `outside_policy_plan_ids`, `below_target_plan_ids` | Alternatives that were found but cannot be offered, and why |
| `search_space` | The advance percentages, extensions and offers evaluated. "None found" is proven only for this set. |

State rules:

- **Safe**: a final or qualified verdict, complete inputs, the current plan feasible in every
  scenario up to the target and within every configured policy. A business already below its
  reserve without the order is never an unconditional Safe: the result is qualified with
  `PRE_EXISTING_RESERVE_SHORTFALL`.
- **Adjust**: the current plan is not Safe and a concrete alternative from the search space is
  feasible up to the target and within every policy (`alternative`).
- **Review**: missing input, a withheld verdict, a data conflict, an unsupported input or an
  analysis limit.
- **Unsafe**: no acceptable alternative in the search space. The reason says whether the plan is
  financially unsafe, prohibited by policy, solvable only outside policy, or solvable only
  below the target scenario.

The engine owns financial eligibility. The backend still owns user authorisation, the current
revision check and enforcement: `eligible_to_apply = true` is not permission to apply.

## 4. `evaluate_plan`

```python
from orderfit_mobile.engine import evaluate_plan, PlanAdjustments
from orderfit_mobile.engine.models import AdvanceTerm, RemainingTerm, Extension

evaluation = evaluate_plan(engine_input)  # the saved terms, exactly
evaluation = evaluate_plan(engine_input, PlanAdjustments(
    advance=AdvanceTerm(amount_minor=150_000_00, date=date(2026, 12, 10)),
    remaining=RemainingTerm(anchor="delivery", days=30),
))
```

- It evaluates exactly the stated plan. It never optimises, replaces or rounds a requested term.
  Anything not stated keeps its saved value.
- The same plan has **identical figures** from `evaluate_plan` and inside the `analyse` search.
  Checked for all 22 reference cases (saved terms) and for all 169 searched plans of the 17
  cases without an advance-linked discount (each re-entered as an explicit plan).
- Adjustments: `advance`, `remaining`, `cost_dates`, `supplier_extension` (explicit days and
  surcharge) and `financing` (an existing offer in the input). Terms outside the owner's search
  caps or a policy are simulated and reported, never eligible.
- `plan_verdict`: `safe`, `not_safe` or `review`. There is no Adjust or Unsafe without a search.
- `PlanInputError(code, message)` for an adjustment that cannot be represented:
  `E-UNKNOWN-COST`, `E-UNKNOWN-OFFER`, `E-IMPLICIT-DISCOUNT` (the saved terms carry a discount
  derived from the advance), `E-MISSING-ANCHOR`, `E-INVALID-PLAN`.
- `input_hash` is the hash of the evaluated input; `base_input_hash` is the saved input's.

## 5. Compatibility and checks (run 2026-12-03, Windows, Python 3.12, `uv --locked`)

| Check | Result |
|---|---|
| `uv run --locked ruff check .` | All checks passed |
| `pytest tests/engine` (existing) | 241 passed |
| `pytest tests/engine/test_payment_plan.py` (new) | 61 passed |
| Full `uv run --locked pytest -q` | 487 passed, 59 skipped, 15 failed: the known P-06 integration dependency (section 6, Pantha 1) |
| The 15, with the P-06 coverage mapping simulated in a scratch plugin only | 46 of 46 passed (`test_engine_compute`, `test_whatif_engine`, `test_cash_and_verdict_accuracy`) |
| `check_legacy_equivalence.py` against `backend_legacy` | 26 of 26 identical apart from the version, null fields, the P-06 gate and `assessment` |

Input hashes of legacy inputs are unchanged: new optional fields left unset are excluded from
the hash.

Not run: database, API, mobile, deployed environment. `ruff format` is not enforced in this
repository and was not applied.

## 6. Integration requirements

### Pantha (backend)

1. **P-06 first.** Map the coverage statement into `EngineInput.baseline_coverage` (see the
   P-06 handoff). Until then every backend evaluation is withheld.
2. **Map explicit terms.** `services/evaluations.py::_to_engine_input` currently sends
   `terms=Terms(anchor="order", days=payment_days)` and these fixed values, which conflict with
   the approved decisions:
   - `deposit_discount_bps_per_10pct=50`: an automatic advance discount (Q7). Remove it and send
     an agreed `discount_minor` in `payment_plan` only when one was agreed.
   - `deposit_lead_days=7`: an assumed advance date (Q6). Send the saved advance date in
     `payment_plan.advance.date`.
   - Stress values without a `source` (Q1): send the business setting or documented default
     and its version.
   Send `payment_plan` with the saved advance (amount or percentage, as entered), its status
   and date, and the remaining payment (date or anchor + days). A received advance must also
   be in the opening balance.
3. **Missing versus zero.** Send `amount: null` for a cost the user has not entered and `0` only
   when the user entered zero. Map production, supplier and other costs to their kinds.
4. **Policy.** Send `policy.max_advance_bps` and `policy.reserve_buffer_minor` only when the
   business configured them; `null` means no rule.
5. **Persist and expose `Result.assessment`** with the evaluation (shared contract change: joint
   PR with Tayeb). `eligible_to_apply` gates nothing on its own: keep authorisation, revision
   and stale-input checks in the backend.
6. **What-if on exact terms.** Use `evaluate_plan` for "what if the advance is X / the payment
   is on date Y" instead of re-running the search. Map `PlanInputError.code` to a 422 field
   error.

### Tayeb (mobile)

- Show `product_state`, `state_reason`, `conditions` and `missing_inputs` from the API. Never
  derive a state, percentage, remaining amount or date in the app.
- Show the three scenarios with their labels, stress values and source.
- Show "missing" and "0" differently for costs.
- Adjust shows `alternative.terms` exactly; Unsafe with `solution_outside_policy` shows which
  policy blocks the alternative.

### Sazid (deployment)

- No new infrastructure, dependency or environment variable. The engine version changes to
  `engine-0.6.0`; stored results from earlier versions stay readable by version.
- Release only together with the backend mapping (Pantha 1–5); do not deploy the engine alone.

## 7. Open items

- No AppQuest task in `docs/appquest/tasks.json` covers P-06 or this work; the tracker is
  unchanged. Add a task before committing if the team wants it tracked.
- Phase 2 items (P-08, the exact minimum advance, policy-aware recommendations, combined
  changes and hypothetical financing) are in the [engine-0.7.0 handoff](ENGINE-0.7.0-HANDOFF.md).
  P-08 changed no golden after all: no reference case has an extension surcharge.
- Deferred to Phase 3: event identity and provenance, settlement, duplicate detection, the
  30-day baseline forecast and the accepted-plan schedule.
