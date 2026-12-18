# EN-08 proposal: financial result contract for the app

**Status:** proposal for review by Tayeb (mobile) and Pantha (backend contracts).
Not merged into any contract file.
**Author:** Samprity (Financial Engine & AI), 2026-11-25.
**Reference:** [FINANCIAL-METHODOLOGY.md](../../architecture/orderfit/FINANCIAL-METHODOLOGY.md),
sections 7 and 8.

EN-08 is done when the fields below are agreed with Tayeb and are present in the evaluation
contract that `mobile/src/lib/api/orderfit.ts` reads. This document is the agreement step.
The contract files it would change are shared: `backend/orderfit_mobile/contracts/` (not
created yet), `mobile/src/lib/api/generated-api.d.ts` and `docs/contracts/`. They change
only in a PR reviewed by both sides (`TEAM_ASSIGNMENT.md`).

## 1. What the screens read today

Review of `mobile/src` at commit `fe5ad46`. These screens consume `EvaluationResultV1`,
`OptionResult`, `ScenarioSummary` and `Series`:

| Screen | Fields read | What the screen shows | Gap |
|---|---|---|---|
| Order impact, `app/(app)/deals/[id]/index.tsx` | `baseline[]` and `as_is.scenarios[]`: `lowest_balance_minor`, `lowest_headroom_minor`, `hard_feasible`, `first_breach_date`; `ranked_candidates.length`; `is_stale`; series `reserve_minor`, `candidate_*_minor` | Safety margin or **funding gap**, lowest cash, shortage start, chart | The funding gap is taken from `lowest_headroom_minor` with its sign stripped (`gapOf`, line 37). That is the **absolute** gap below the reserve. The engine's funding gap (`max_funding_gap`) is measured against `min(reserve, baseline)`. The two differ whenever the business is already below the reserve without the order. The screen then blames the order for a shortfall it did not cause. |
| Order impact, "without the order" tab | `baseline[].hard_feasible` as "safe" | Safe / unsafe badge | For the decline row `hard_feasible` is **always true**: the baseline cannot violate its own floor. A business already below its reserve is shown as safe with a negative "safety margin". The contract needs an absolute shortfall field. |
| Negotiate, `deals/[id]/negotiate.tsx` | option `option_key`, `parameters.deposit_pct`, base `lowest_balance_minor`, `first_breach_date`, `hard_feasible`; `recommended_option_key`; `ranked_candidates` | Recommended terms, result chart | No deposit **amount**, due date or concession is available, so the screen can show only a percentage. It also compares `deposit_pct × 100` with the business advance policy cap (line 35). That policy exists only in mock storage. |
| Approve, `deals/[id]/approve.tsx` | `parameters.deposit_pct`, `hard_feasible`, `option_key` | "Advance: 30 %" | The approver sees the percentage, not the amount and date being committed. |
| Order fitting, `components/OrderFitting.tsx` | mock `FitResult`: `funding_gap_minor`, `lowest_balance_minor`, `first_breach_date`, `baseline_first_breach_date`, `coverage_through`, `beyond_coverage`, `reserve_minor` | Fitted plan, gap before and after | These fields come from the TypeScript mock engine (`lib/mock/order-fitting.ts`), not from the server contract. Live mode shows the feature as unavailable. The list shows which figures the design already needs from the server. |

Risk level does not appear on any screen yet. The screens show safe/unsafe from one
scenario's `hard_feasible`. The engine's resilience level (0–3) is not in the contract.

## 2. Compatibility rules

1. **Additive only.** No existing field is removed, renamed or given a new meaning.
   `schema_version` stays `"evaluation.v1"`.
2. `first_breach_date` keeps its current meaning: the order-caused breach date, otherwise
   the absolute shortfall date. The description is marked deprecated in favour of the two
   explicit fields below (audit P-05). Its value does not change.
3. New fields are **required in the server response**. The mobile backend has no stored
   evaluations yet, so nothing needs backfilling. Old clients ignore unknown fields.
4. Every new value is a copy or a pure selection of an engine output. The mapper does no
   arithmetic, so `engine-0.2.1` outputs are unchanged and no calculator version change
   is needed.
5. Money is a decimal integer string in minor units (`MoneyMinor`), as everywhere else.
   Dates are ISO calendar dates.
6. `ForkView.outcome` and `ForkView.source_result` reuse `EvaluationResultV1`, so what-if
   results get the same fields automatically.

## 3. New fields

Engine names refer to `backend/orderfit_mobile/engine/models.py`. The mapping location is
the future evaluation mapper (ported from `backend_legacy/orderfit/services/evaluations.py`).

### 3.1 `ScenarioSummary` (each of `baseline[]` and `OptionResult.scenarios[]`)

| Field | Type | Null | Meaning | Engine source |
|---|---|---|---|---|
| `max_funding_gap_minor` | `MoneyMinor`, ≥ 0 | no | Extra cash needed on the worst day to remove every order-caused breach. `"0"` when feasible. Always `"0"` on the baseline rows. | `ScenarioMetrics.max_funding_gap` |
| `shortage_days` | integer ≥ 0 | no | Number of days the order pushes cash below the required level | `ScenarioMetrics.order_caused_violation_days` |
| `first_order_caused_breach_date` | `BizDate` | yes | First day the order pushes cash below `min(reserve, baseline)`; null when none | `ScenarioMetrics.first_violation_date` |
| `first_reserve_shortfall_date` | `BizDate` | yes | First day cash is below the reserve for any reason, including a pre-existing shortfall; null when never | `ScenarioMetrics.first_shortfall_date` |
| `absolute_gap_minor` | `MoneyMinor`, ≥ 0 | no | Largest amount by which cash falls below the reserve, whatever the cause | `ScenarioMetrics.absolute_gap_vs_reserve` |
| `lowest_balance_date` | `BizDate` | no | Earliest day the lowest balance is reached | `ScenarioMetrics.lowest_date` |
| `final_balance_minor` | `MoneyMinor` (signed) | no | Closing balance on the last day of the horizon | `ScenarioMetrics.final_balance` |

### 3.2 `OptionResult`

| Field | Type | Null | Meaning | Engine source |
|---|---|---|---|---|
| `resilience_level` | integer 0–3 | no | 0 breaches in base; 1 base only; 2 base and downside; 3 all three scenarios. This is the **risk level**. Display wording is a label for the number; it is never derived from other fields in the app. | `Candidate.resilience` |
| `net_revenue_minor` | `MoneyMinor`, ≥ 0 | no | Order value after the deposit concession; `"0"` for decline | `Candidate.revenue_net` |
| `concession_minor` | `MoneyMinor`, ≥ 0 | no | Discount given to the customer for the deposit | `Candidate.concession` |
| `surcharge_minor` | `MoneyMinor`, ≥ 0 | no | Supplier surcharge for the payment extension | `Candidate.surcharge` |
| `profit_before_financing_minor` | `MoneyMinor` (signed) | no | Net revenue − incremental costs − surcharge, base scenario | `Candidate.profit_before_financing` |
| `excluded_cost_keys` | `string[]` | no (may be empty) | Cost lines left out because they are not incremental (for example stock already owned) | `Candidate.excluded_costs` |
| `cash_terms` | `DatedEvent[]` | no (empty for decline) | The option's own dated cash movements in the base scenario: deposit, final receipt, costs on their (extended) dates, loan draw, fee, interest and repayment. These are the counter-terms with exact amounts and dates. Zero-amount movements are omitted. | `Candidate.events["base"]` filtered to scope `order` and `financing`, via the existing pure mapping `dated_commitment_events` (`backend_legacy/orderfit/agent/nodes/compute.py:181`) |

`DatedEvent` is the existing contract type (`backend_legacy/orderfit/contracts/workflow.py:436`):
`event_key`, `scope` (`order` or `financing`), `source_id`, `kind`, `event_date`,
`amount_minor` (positive), `direction`, `certainty`. No new type is needed.

### 3.3 `EvaluationResultV1`

| Field | Type | Null | Meaning | Engine source |
|---|---|---|---|---|
| `target_resilience_level` | integer 1–3 | no | Level the owner's target scenario requires (base 1, downside 2, severe 3); `meets_target` = `resilience_level ≥ target_resilience_level` | `engine.evaluation.target_level` on the confirmed input |
| `minimum_change` | object | yes | Present only when the decision is `decline_or_renegotiate` because no plan is cash-feasible; null otherwise | `Result.diagnostics["minimum_change"]` |
| `minimum_change.min_deposit_pct` | integer 0–100 | yes | Smallest deposit (1 % grid) that alone makes the order base-feasible; null when no deposit is enough | `min_deposit_pct_with_no_other_lever` |
| `minimum_change.max_funding_gap_as_is_minor` | `MoneyMinor`, ≥ 0 | yes | Funding gap of the order as offered | `max_funding_gap_accept_as_is` |
| `minimum_change.first_breach_with_full_deposit` | `BizDate` | yes | First breach even with a 100 % deposit; null when a full deposit fixes it | `first_violation_date_even_with_100pct_deposit` |

The engine computes `minimum_change` only when no plan is feasible, and only when the
reason is cash rather than profit. The contract makes that explicit instead of asking the
mapper to run the engine a second time.

### 3.4 Not changed

`Series` and `SeriesPoint` already carry the full daily timeline, and `Tolerance` already
carries delay tolerance. Neither changes. `SensitivityResult.profit_minor` stays as it is
(audit P-13 is handled separately).

## 4. Example (audit case H2, 30 % deposit, base scenario)

```json
{
  "option_key": "dep30",
  "resilience_level": 0,
  "net_revenue_minor": "59100000",
  "concession_minor": "900000",
  "surcharge_minor": "0",
  "profit_before_financing_minor": "19100000",
  "excluded_cost_keys": ["inv1"],
  "cash_terms": [
    {"event_key": "order:lab1", "scope": "order", "source_id": "lab1", "kind": "labour",
     "event_date": "2026-12-12", "amount_minor": "5000000", "direction": "out", "certainty": "confirmed"},
    {"event_key": "order:order_deposit", "scope": "order", "source_id": "order_deposit",
     "kind": "order_deposit", "event_date": "2026-12-08", "amount_minor": "17730000",
     "direction": "in", "certainty": "expected"},
    {"event_key": "order:order_receipt_1", "scope": "order", "source_id": "order_receipt_1",
     "kind": "order_final_receipt", "event_date": "2027-01-14", "amount_minor": "41370000",
     "direction": "in", "certainty": "expected"},
    {"event_key": "order:sup1", "scope": "order", "source_id": "sup1", "kind": "supplier_payment",
     "event_date": "2026-12-05", "amount_minor": "35000000", "direction": "out", "certainty": "confirmed"}
  ],
  "scenarios": [{
    "scenario": "base",
    "max_funding_gap_minor": "2270000",
    "shortage_days": 9,
    "first_order_caused_breach_date": "2026-12-12",
    "first_reserve_shortfall_date": "2026-12-12",
    "absolute_gap_minor": "2270000",
    "lowest_balance_date": "2026-12-12",
    "final_balance_minor": "64100000"
  }]
}
```

Every value above was read from `orderfit_mobile.engine` on audit case H2 (2026-11-25).
Only the JSON field names are proposed. Hand check:

- **Shortage days:** the trough is 77,300 from 12 Dec through 20 Dec. On 20 Dec the
  collection arrives after the day's trough, so that day breaches too. That gives 9 days.
- **Final balance:** 500,000 − 400,000 + 591,000 − 200,000 + 150,000 = 641,000.
- **Other fields:** they match audit case H2
  (`backend/tests/engine/test_audit_hand_cases.py::test_h2_thirty_percent_deposit_with_concession`).

## 5. Dependencies on Pantha's `ConfirmedInputV1`

The engine takes an `EngineInput`. The application gets there only through the
confirmed-input snapshot: `ConfirmedInputV1` is mapped to `EngineInput` by `to_engine_input`
(`backend_legacy/orderfit/agent/nodes/compute.py:46`). The mobile backend has no
`contracts/` package yet, so that boundary cannot be ported.

### 5.1 Fields the engine needs from the confirmed input

| `EngineInput` | From `ConfirmedInputV1` | Note |
|---|---|---|
| `as_of`, `currency`, `exponent` | `start_date`, `currency`, `exponent` | |
| `opening_balance`, `reserve` | `opening_cash_minor`, `reserve_minor` | decimal string → int |
| `baseline_events[]` | `baseline_events[]`: `event_id`, `event_date`, `amount_minor`, `direction`, `kind`, `certainty`, `invoice_ref` | evidence stays outside the engine |
| `order.revenue`, `anchor_dates`, `terms` | `order.order_value_minor`, `order_date`, `invoice_date`, `delivery_date`, `payment_basis`, `payment_days`, `convention` | |
| `order.deposit_discount_bps[_per_10pct]` | same names on `order` | |
| `order.costs[]` | `order.costs[]`: `cost_key`, `event_date`, `amount_minor`, `kind`, `incremental`, `is_deferrable`, `invoice_ref` | |
| `financing_offers[]` | `offers[]`; `kind` → `shape`; `fee_flat_minor` → `fee_flat`; `min/max/step_minor` | `financing_selection` pins `min = max` to the selected amount. `interest_method` (`flat_term`) is dropped by the mapper (audit P-01). |
| `owner` | `owner`: priorities, `min_order_profit_minor`, `max_financing_cost_minor`, `target_scenario`, `close_call_bps`, `max_deposit_concession_bps`, `max_supplier_extension_days` | |
| `strategy_space` | `strategy_space`: `deposit_pcts`, `deposit_lead_days`, `extensions`, `offer_ids` | `stages` fixed to `[1]` |
| `scenarios` | `scenarios.downside`, `scenarios.severe` | `deposit_follows_delay` → `deposit_follows_customer_delay` |
| `scan_days`, `max_work_units`, `sensitivity` | `analysis.*` | sensitivity field names are mapped to engine paths |
| `uncertain_inputs`, `review_issues` | **not mapped** | value-of-information reruns never run in production; `voi_questions` come from `analysis.uncertainty_questions` |

The result mapper also needs `business_id`, `deal_id`, `input_version`,
`financial_revision`, `coverage_through`, `assumptions` and `owner.target_scenario`.

### 5.2 Blocked until `ConfirmedInputV1` lands in `backend/orderfit_mobile/contracts/`

| Work | Why it is blocked | Owner |
|---|---|---|
| Compute boundary (`to_engine_input`, `compute`, canonical snapshot hash) | needs the contract type | Samprity, on Pantha's contract |
| Evaluation mapper and `EvaluationResultV1` DTO, including the EN-08 fields | needs the contract types and the shared DTO module | Pantha with Samprity |
| `test_compute_adapter.py` (3 legacy tests) | imports `ConfirmedInputV1` and `compute` | Samprity |
| `reference_input_hash`, staleness, persistence, series endpoint | needs snapshot identity and storage | Pantha |
| BE-09 what-if forks (`fork_snapshot`) | operates on `ConfirmedInputV1` | Samprity |
| EN-06 / EN-07 inputs (cancellation date, dishonoured receipt, charges) | must become snapshot fields | Pantha with Samprity |
| Mobile type regeneration and mock data | follows the merged contract | Tayeb |

### 5.3 Independent of `ConfirmedInputV1` (can proceed now)

| Work | Status |
|---|---|
| Engine port into `backend/orderfit_mobile/engine/` | done; byte-identical to legacy |
| Engine unit, reference and boundary tests | done (115 engine tests); see the [archived migration report](../../archive/appquest/ENGINE-MIGRATION.md) |
| Independent audit cases H1–H8 | done (32 checks in `backend/tests/engine/test_audit_hand_cases.py`) |
| Engine-level design and tests for P-01…P-13 fixes | can start; any output change ships as a new calculator version |
| EN-06 / EN-07 engine scenario logic against `EngineInput` | can start; the snapshot fields follow |
| This proposal | ready for review |

## 6. Questions for review

1. **Tayeb:** are `max_funding_gap_minor` and `absolute_gap_minor` enough to replace `gapOf`
   on the Order impact screen, with the "without the order" tab using
   `first_reserve_shortfall_date` and `absolute_gap_minor` instead of `hard_feasible`?
2. **Tayeb:** should Negotiate and Approve show `cash_terms`, so the approver sees the
   deposit amount and date rather than a percentage?
3. **Pantha:** should `DatedEvent` live in `backend/orderfit_mobile/contracts/` next to
   `EvaluationResultV1`, as it did in the legacy layout?
4. **Both:** what wording maps `resilience_level` 0–3 to user-facing risk copy, in English
   and Bangla? The number stays the contract.
