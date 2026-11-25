# EN-07 engine handoff for BE-10 (payments and cheques)

**For:** Pantha (BE-10). **From:** Samprity (EN-07). **Date:** 2026-11-26.
**Engine:** `engine-0.3.0` in `backend/orderfit_mobile/engine/` on branch `dev/financial-ai`.
**Design and sources:** [EN-07-RESEARCH.md](../architecture/orderfit/EN-07-RESEARCH.md).

## Status

| Part | Status |
|---|---|
| Engine: dishonour inputs, event transformation, validation, separate loss reporting | **Done at engine level**, with tests and fixtures |
| `ConfirmedInputV1` fields that carry dishonours into the engine | **Not done.** Pantha's contract; nothing in `backend/orderfit_mobile/contracts/` yet |
| Compute boundary mapping (`ConfirmedInputV1` → `EngineInput.known_dishonours`) | **Not done.** Blocked on the contract |
| BE-10 records, routes, storage, roles, audit | **Not done** (BE-10) |
| `EvaluationResultV1` fields for dishonour reporting | **Not done.** Belongs with the EN-08 proposal; shared contract |
| App screens (FE-11) | **Not done** (Tayeb) |

End-to-end cheque handling is **not** complete. Only the engine can calculate it today.

## 1. Engine inputs

All models are strict and frozen (`extra="forbid"`). Money is integer minor units. Dates are
ISO calendar dates. **No field has a financial default.**

### Where a dishonour goes

| Use | Field | Applies in |
|---|---|---|
| A dishonour that **happened** (recorded by BE-10) | `EngineInput.known_dishonours: list[Dishonour] \| None` (max 50) | base, downside, severe and every delay scan |
| "What if this cheque bounces" | `EngineInput.scenarios.downside \| severe .dishonours: list[Dishonour] \| None` (max 20 each) | that scenario only |

An empty list is treated as `None`, so an input with no dishonours keeps its
`engine-0.2.1` input hash.

### `Dishonour`

| Field | Type | Required | Rule |
|---|---|---|---|
| `id` | string 1–100 | yes | Unique within the dishonours applied to one scenario. Used in generated event ids. |
| `mode` | `"not_cleared"` \| `"reversed"` | yes | `not_cleared`: the expected receipt never arrives (the normal BACPS case). `reversed`: the credit happened and is debited back later. |
| `target_scope` | `"baseline"` \| `"order"` | with a target | |
| `target_event_id` | string | with a target | Baseline: the id of an **inflow** baseline event, not `loan_draw`. Order: `order_deposit` or `order_receipt_1`. |
| `reversed_amount` | positive int | `reversed` without a target | For a credit already in the opening balance |
| `reversal_date` | date | `reversed` | On or after the target date and on or after `as_of` |
| `return_reason_code` | int 1–29 | no | BACPS Annexure 2 code; used only for warnings |
| `cheque_issue_date` | date | no | Six-month validity warning only |
| `recoveries` | list of `Recovery` (max 10) | yes (may be empty) | Empty means "no scheduled recovery" |
| `charges` | list of `Charge` (max 10) | yes (may be empty) | Only charges actually debited to the business |
| `remainder` | `"outstanding"` \| `"irrecoverable"` | **yes** | What the unrecovered amount is. Never inferred. |

### `Recovery`

| Field | Type | Rule |
|---|---|---|
| `date` | date | On or after the dishonoured receipt (`not_cleared`) or the reversal (`reversed`) |
| `amount` | positive int | Baseline targets or target-less reversals only |
| `bps_of_target` | int 1–10,000 | Any target; **required** for order receipts, whose amount differs per plan |
| `via` | `"re_presentment"` \| `"direct_payment"` \| `"legal_recovery"` \| `"other"` | |
| `certainty` | `"confirmed"` \| `"expected"` \| `"assumed"` | Required; no default |
| `recovery_ref` | string | The BE-10 record id; used for duplicate detection |

Use exactly one of `amount` or `bps_of_target` per recovery, and one measure per dishonour.
When the bps shares add up to 10,000, the last share takes the exact remainder.

### `Charge`

| Field | Type | Rule |
|---|---|---|
| `date` | date | On or after the dishonoured receipt |
| `amount` | positive int | From the bank statement; never defaulted |
| `certainty` | as above | Required |
| `charge_ref` | string | Bank-statement reference; used for duplicate detection |

## 2. What the engine does

1. **Exclusion from other stresses:** the targeted receipt is excluded from customer
   delay, haircut, AR delay and deposit-follows-delay.
2. **The transformation:**
   - `not_cleared` removes the target.
   - `reversed` keeps it and adds a `cheque_return` outflow of the same amount on
     `reversal_date`.
   - Each recovery becomes a `cheque_recovery` inflow.
   - Each charge becomes a `bank_charge` outflow.
3. **Both series:** the same transformation runs on the series with the order and on the
   series without it. A baseline cheque therefore moves the reserve floor with the baseline,
   and the order is not blamed for it.
4. **Horizon:** it is extended to cover every recovery, charge and reversal date (ceiling
   1,095 days).

Generated event ids, with scope as the target's (`baseline` for a target-less reversal):

| Event | Id | Direction | Certainty |
|---|---|---|---|
| Reversal | `{id}:return` | out | `confirmed` if recorded, `assumed` if what-if |
| Recovery k | `{id}:recovery:{k}` | in | the recovery's certainty |
| Charge j | `{id}:charge:{j}` | out | the charge's certainty |

## 3. Engine outputs

Profit fields (`net_profit`, `profit_before_financing`) are **unchanged** by any dishonour.
Cash effects appear in the existing scenario metrics and daily series. Separately,
`Candidate.scenarios[name].dishonours` lists one `DishonourEffect` per dishonour applied in
that scenario. It is `null` when none applies.

| Field | Meaning |
|---|---|
| `dishonour_id`, `source` (`recorded` \| `what_if`), `target_scope`, `target_event_id`, `mode` | identity |
| `applicable` | false when the target is not in this plan's events (for example an order receipt in the baseline series, or a deposit in a 0 % plan); all amounts are then 0 |
| `attributed_to` | `order` for order receipts; `baseline` otherwise |
| `dishonoured_minor` | the cheque amount removed or reversed |
| `recovered_minor` | sum of recoveries (all inside the horizon) |
| `unrecovered_minor` | dishonoured − recovered |
| `outstanding_receivable_minor` | unrecovered, when `remainder = outstanding` |
| `irrecoverable_loss_minor` | unrecovered, when `remainder = irrecoverable` |
| `bank_charges_minor` | sum of charges |

Example: fixture D2, the order's final receipt bounces, with a 66.67 % recovery. Real engine
output:

```json
{
  "dishonour_id": "D2", "source": "recorded", "target_scope": "order",
  "target_event_id": "order_receipt_1", "mode": "not_cleared", "applicable": true,
  "attributed_to": "order", "dishonoured_minor": 60000000, "recovered_minor": 40002000,
  "unrecovered_minor": 19998000, "outstanding_receivable_minor": 19998000,
  "irrecoverable_loss_minor": 0, "bank_charges_minor": 50000
}
```

Generated events in that plan's base scenario:

- `order:D2:recovery:1`: 2027-02-10, 40,002,000, in, `cheque_recovery`, assumed
- `order:D2:charge:1`: 2027-01-14, 50,000, out, `bank_charge`, confirmed

## 4. Usage examples

Recorded: a customer's cheque `ar1` was returned for insufficient funds. A 500.00 bank
charge was debited. No recovery is scheduled yet.

```json
"known_dishonours": [{
  "id": "chq-0001", "mode": "not_cleared",
  "target_scope": "baseline", "target_event_id": "ar1",
  "return_reason_code": 1, "cheque_issue_date": "2026-11-18",
  "recoveries": [],
  "charges": [{"date": "2026-12-20", "amount": 50000, "certainty": "confirmed",
               "charge_ref": "STMT-2026-12-20-07"}],
  "remainder": "outstanding"
}]
```

What-if: the deposit bounces and is recovered by re-presentment. This is only tested in
the downside scenario.

```json
"scenarios": {"downside": {"order_receipt_delay_days": 15, "dishonours": [{
  "id": "whatif-deposit", "mode": "not_cleared",
  "target_scope": "order", "target_event_id": "order_deposit",
  "recoveries": [{"date": "2026-12-22", "bps_of_target": 10000,
                  "via": "re_presentment", "certainty": "assumed"}],
  "charges": [], "remainder": "outstanding"}]}, "severe": {}}
```

Credited, then reversed: the credit is already in the opening balance, and the remainder is
declared irrecoverable by an authorised user.

```json
{"id": "chq-0002", "mode": "reversed", "reversed_amount": 12000000,
 "reversal_date": "2026-12-03", "recoveries": [],
 "charges": [{"date": "2026-12-03", "amount": 20000, "certainty": "confirmed"}],
 "remainder": "irrecoverable"}
```

## 5. Validation errors

**Input shape: Pydantic `ValidationError`** (rejected before the engine runs; map to HTTP 422):

| Condition | Message contains |
|---|---|
| `target_scope` without `target_event_id`, or the reverse | `go together` |
| Order target other than `order_deposit` / `order_receipt_1` | `order target` |
| `not_cleared` without a target, or with reversal fields | `no reversal fields` |
| `reversed` without `reversal_date` | `reversal_date` |
| `reversed` with both or neither of a target and `reversed_amount` | `either a target or a reversed_amount` |
| Recovery with both or neither of `amount` and `bps_of_target` | `exactly one` |
| `amount` recovery on an order receipt | `bps_of_target` |
| bps shares over 10,000 | `exceed` |
| Missing `remainder` or `certainty`; zero or negative amounts | field error |

**Data conflicts:** decision `blocked_data_conflict`, with codes in
`diagnostics.escalations`:

| Code | Condition |
|---|---|
| `E-INVALID-TARGET` | Target is not an inflow baseline event (or is a `loan_draw`), or `order_deposit` when no plan has a deposit |
| `E-DATE-IN-PAST` | A recovery, charge or reversal is before `as_of` |
| `E-DATE-ORDER` | Reversal before the target date; recovery before the dishonour; charge before the dishonoured receipt |
| `E-INVALID-RECOVERY` | Amounts and bps mixed in one dishonour |
| `E-RECOVERY-EXCEEDS` | Recovery amounts above the dishonoured amount |
| `E-DUPLICATE-DISHONOUR` | The same id or the same receipt is dishonoured twice in one scenario (recorded + what-if counts) |
| `E-DUPLICATE-RECOVERY` | `recovery_ref` equals a baseline event's `invoice_ref`, or is used twice |
| `E-DUPLICATE-CHARGE` | `charge_ref` equals a baseline event's `invoice_ref`, or is used twice |

**Warnings:** in `diagnostics.flags`. They never change a figure, and legal deadlines never
create a recovery.

| Code | Condition | Source |
|---|---|---|
| `W-REPRESENTMENT-LIMIT` | More than two `re_presentment` recoveries | BACPS Part I §6.15, Part II §3.7 |
| `W-REPRESENTMENT-NOT-ALLOWED` | `re_presentment` with a non-re-presentable reason code (2, 3, 5, 6, 7, 9, 10, 11, 13, 15, 17, 18, 19) | BACPS Annexure 2 |
| `W-REPRESENTMENT-STALE` | `re_presentment` dated after the cheque's six-month validity (issue date + 6 calendar months, clamped to month end) | BACPS Part I §6.14; NI Act s.138(a) |

## 6. Rules BE-10 must follow

1. **One source per fact.** A returned cheque reaches the engine as a dishonour on its
   original receipt. Do not also delete or edit that baseline event, and do not also add
   the recovery or charge as baseline events. Pass the BE-10 record ids as `recovery_ref`
   and `charge_ref`, so the engine can reject duplicates.
2. **Never generate amounts or dates.** Recoveries, charges and the remainder come from a
   person or the bank statement. Legal deadlines (NI Act s.138/s.141) are information only.
3. **Who may declare `irrecoverable`:** an authorised role, recorded in the audit trail
   (open decision U4).
4. **Staleness:** recording, changing or removing a dishonour makes existing evaluations
   stale.
5. **Order receipts:** use `bps_of_target`, because the receipt amount depends on the plan.
6. **Re-presentment count:** BACPS allows at most two re-presentments. Keep the count on the
   cheque record; the engine only warns.

## 7. Open decisions

| # | Decision | Owner |
|---|---|---|
| U4 | Which role may declare an amount irrecoverable | Pantha / product |
| U5 | Keep the BACPS/NI Act checks as warnings (implemented) or make them blocking | Product |
| U8 | Whether a bank charge recovered from the drawer is supported (currently **not**) | Product |
| – | `EvaluationResultV1` fields for `DishonourEffect` (extension of the EN-08 proposal) | Pantha + Samprity + Tayeb |

## 8. How to check the engine

From `backend/`:

```sh
uv run --locked pytest -q tests/engine/test_dishonour.py
PYTHONPATH=../backend_legacy uv run --locked python tests/engine/check_legacy_equivalence.py
```
