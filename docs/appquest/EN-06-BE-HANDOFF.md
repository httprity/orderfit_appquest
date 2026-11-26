# EN-06 handoff for the backend (Pantha)

**From:** Samprity (Financial Engine & AI), 2026-11-26. **Engine:** `engine-0.4.0`.
**Scope:** engine only. No backend, database, API, contract or app file was changed.
Design and decisions: [EN-06-RESEARCH.md](../architecture/orderfit/EN-06-RESEARCH.md).

## What the engine now accepts

Two new optional inputs on `orderfit_mobile.engine.models` (both `None` when empty, so an
input without them hashes exactly as before):

| Field | Meaning |
|---|---|
| `EngineInput.known_cancellations: list[Cancellation]` | Cancellations that **happened**, of accepted orders already in the baseline (`target_scope = "baseline"` only). Applied in every scenario and delay scan |
| `Stress.cancellations: list[Cancellation]` | What-if cancellations in that scenario only, of the order under evaluation (`"order"`) or of an accepted order (`"baseline"`) |

`Cancellation` (all money in minor units; nothing is defaulted or guessed):

| Field | Notes |
|---|---|
| `id`, `cancellation_date` | |
| `target_scope` | `order` or `baseline` |
| `baseline_event_ids` | Baseline scope: the accepted order's obligation ids (the `EventInput.id` you already send) |
| `kept_receipt_bps` | 0 = full cancellation; otherwise the share of each unpaid receipt still owed |
| `statuses[]` | `{event_id, status}`. Required for every outflow on or after the date (`committed` / `avoided`) and every event dated **on** the date (`settled` / `unpaid` / `committed` / `avoided`) |
| `advance_outcome` | `retained` or `refunded` (refund flows required iff `refunded`) |
| `flows[]` | `advance_refund` (order scope: `bps_of_received`; baseline: `amount`), `customer_compensation`, `supplier_cancellation_charge`, `salvage_proceeds`; each dated, with `certainty` and optional `ref` |
| `received_before_as_of`, `paid_before_as_of` | Baseline scope: this order's money already inside the opening balance. Refunds are checked against it |
| `unrecovered_spend` | `open`, `partly_written_off` (+ `written_off_amount`) or `written_off`. Owner-declared |

## What comes back

`ScenarioMetrics.cancellations: list[CancellationEffect] | None` per plan and scenario,
`null` without cancellations. Key fields: `cash_effect_minor`, `net_order_cash_minor`,
`unrecovered_spend_minor`, `confirmed_loss_minor`, `still_unrecovered_minor`, refund and
cost breakdowns. `Candidate.net_profit` never changes. Keep projected profit, cancellation
impact (cash effect, unrecovered spend) and confirmed loss as **separate** fields in the API.

New decisions/escalations to handle:

| Result | Codes |
|---|---|
| `needs_input` | `E-CANCELLATION-UNCLASSIFIED-COST`, `E-CANCELLATION-STATUS-UNKNOWN` (ask the owner) |
| `blocked_data_conflict` | `E-CANCELLATION-SCOPE`, `-TARGET`, `-STATUS`, `-AVOIDED-PAST`, `-REFUND-EXCEEDS`, `E-DUPLICATE-CANCELLATION`, `E-DUPLICATE-CANCELLATION-FLOW`, `E-DATE-ORDER`, `E-DATE-IN-PAST` |
| warning | `W-CANCELLATION-NO-EFFECT` |

## What the backend needs (separate task, your call on design)

1. **Store cancellations** immutably: who, when, date, statuses, flows, evidence; corrections
   are new revisions.
2. **Send the accepted order's obligation ids** in `baseline_event_ids`
   (`mobile.obligation.accepted_order_id` already links them).
3. **One source rule:** do not delete or edit the accepted order's obligations when a
   cancellation is recorded. Send the cancellation instead; otherwise money is removed twice.
   Refunds, charges, compensation and resale go in `flows`, not as new obligations
   (`ref` duplicates are rejected).
4. **Money before `as_of`:** fill `received_before_as_of` / `paid_before_as_of` from your
   records, or leave 0 (refunds above it are then blocked, never guessed).
5. **Roles:** who may record a cancellation, a refund, a charge, a resale, or a write-off.
6. **Contract and app:** expose the effect fields with Tayeb (FE); regenerate mobile types.
7. Related open note: [NOTE-RECEIVABLE-CERTAINTY-FOR-PANTHA.md](NOTE-RECEIVABLE-CERTAINTY-FOR-PANTHA.md).

## Evidence

- `backend/tests/engine/test_cancellation.py`: 14 hand-calculated fixtures
  (`docs/architecture/orderfit/fixtures/cancellation/`, C1–C6i) and focused tests.
- Without cancellations, 39 existing inputs (reference cases, audit cases, EN-07 D1–D6i)
  give output identical to `engine-0.3.0` apart from the version string.
