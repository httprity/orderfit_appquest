# Implementation plan for the financial audit findings

**Date:** 2026-11-25 · **Owner:** Samprity, with the named reviewers ·
**Reference:** [FINANCIAL-METHODOLOGY.md](../../architecture/orderfit/FINANCIAL-METHODOLOGY.md), section 7.

This is a plan, not a change. Nothing here has been implemented.

## Rules for every item

- An item that changes any engine output ships as a new calculator version (`engine-0.3.0`
  or later). It gets:
  - new reference cases
  - updated audit tests in `backend/tests/engine/test_audit_hand_cases.py`, changed
    deliberately and with a reason
  - no regeneration of the existing `expected/` files
- An item that changes a shared contract (`backend/orderfit_mobile/contracts/`,
  `mobile/src/lib/api/*.ts`) goes through a PR reviewed by both sides.
- An item that changes a screen is Tayeb's. An item that changes routes, storage or the
  confirmed input is Pantha's. This plan only says what each needs.

## Priority items

### P-01: flat per-term interest that looks like an annual rate (High)

| | |
|---|---|
| Problem | `interest_bps` is charged once on the principal for the whole term. Someone, or the AI, entering an annual rate gets a cost that is wrong by `365 / term_days`. |
| Step 1, no output change | In the new offer contract, keep `interest_method: "flat_term"` mandatory and describe `interest_bps` as "per term" in the schema. Where an offer is shown or approved, show the engine's own cost in currency (`financing_cost_minor`, loan `cash_terms`). AI extraction must not fill `interest_bps` unless the source states the term rate; otherwise it raises a review question. |
| Step 2, engine change | Optionally add `interest_method: "simple_annual"` with an explicit day-count (`actual/365`), converted inside the engine. This becomes `engine-0.3.0`, with reference cases for 30, 90 and 365-day terms. |
| Owners | Samprity (engine, AI guard); Pantha (offer contract); Tayeb (display) |
| Depends on | `ConfirmedInputV1` offer contract; EN-08 `cash_terms` |
| Done when | No path can store or show an interest figure without its method; a test proves an annual rate cannot reach `interest_bps` silently |

### P-05: one breach date for two different meanings (Medium; visible bug today)

| | |
|---|---|
| Problem | `first_breach_date` merges "the order causes a breach" with "cash is below the reserve anyway". The Order impact screen also strips the sign from `lowest_headroom_minor` to show a "funding gap", and treats the baseline's `hard_feasible` (always true) as "safe". A business already below its reserve is shown as safe and the order is blamed for the whole gap. |
| Change | EN-08 fields: `first_order_caused_breach_date`, `first_reserve_shortfall_date`, `max_funding_gap_minor`, `absolute_gap_minor`. These are copies of engine values, so no engine change. Then Tayeb replaces `gapOf` and the baseline badge. |
| Owners | Samprity and Pantha (contract); Tayeb (screens) |
| Depends on | EN-08 agreement; compute boundary |
| Done when | For audit case H5 (pre-existing breach) the app shows the baseline as below the reserve, the order as not causing it, and a funding gap of 0 |

### P-06: missing baseline data treated as zero (High for real use)

**Status (2026-12-03):** engine side implemented as `engine-0.5.0` on `dev/financial-ai`, not
merged. The rules were revised from this plan: verdicts are withheld (not only warned) until
records are confirmed or the gap is acknowledged. Backend and app integration are release
prerequisites. See [P-06-COVERAGE-HANDOFF.md](../../appquest/P-06-COVERAGE-HANDOFF.md).

| | |
|---|---|
| Problem | When entered cash events end before the order's last possible receipt, later obligations are treated as zero. Only `W-BASELINE-COVERAGE` is raised. `ConfirmedInputV1.coverage_acknowledgement` exists, but the legacy store always writes it as `null` and nothing enforces it. |
| Change | Service rule, no engine change: confirming a snapshot that has a coverage gap requires a recorded acknowledgement from an authorised user, and the evaluation shows `coverage_through` and the gap. A later engine option (`engine-0.3.0`) could make the gap blocking. |
| Owners | Pantha (confirmation rule, audit trail); Tayeb (banner already exists in the mock as `beyond_coverage`); Samprity (tests) |
| Depends on | `ConfirmedInputV1` in the new backend |
| Done when | A snapshot with a gap cannot be evaluated without an acknowledgement, and the acknowledgement is in the audit trail |

### P-11: a second financial engine in the mobile app (High for migration)

| | |
|---|---|
| Problem | `mobile/src/lib/mock/order-fitting.ts` decides order fitting in TypeScript. Its rules differ from `engine-0.2.1`: absolute reserve, advance on the gross value, advance on day 1, and four levers the engine does not have. It is mock-only today. |
| Step 1 | Write a fitting contract: inputs (fixed advance, business advance policy) and outputs (the same `OptionResult` shape plus actions). Map each mock lever: "defer supplier" is the existing extension; "collect receivables early", "stage production" and "work milestones" are new or deferred engine levers. Agree which ones the product needs. |
| Step 2 | Implement the agreed levers in the engine (`engine-0.3.0`), with reference cases and a server endpoint. The mock then calls a recorded server response or is removed. |
| Owners | Samprity (engine, contract draft); Pantha (endpoint); Tayeb (switch the UI, delete the TypeScript engine) |
| Depends on | Compute boundary; EN-08 |
| Done when | No financial calculation remains in `mobile/src`, and fitting results in mock mode come from recorded server output |
| Timing | After the 30 Nov submission unless the demo needs fitting in live mode |

### P-12: live AI what-if values not tied to the request (Medium)

| | |
|---|---|
| Problem | A live-model what-if change (for example `customer_delay_days: 30`) is checked for type and range, but not against the words the person typed. |
| Change | In the ported `agent/llm.py` boundary (BE-09): accept a proposed integer only if the same number appears in the instruction (ASCII or Bangla digits, after the existing canonicalisation); otherwise return the clarification path. The fork view keeps showing the parsed change before results. Recorded and template modes keep their own grammar. |
| Owners | Samprity |
| Depends on | Porting `agent/`; BE-01 for live use from the app |
| Done when | A test where the model returns a value absent from the instruction yields a clarification, not a fork |

## Other findings (after the priority items)

| ID | Plan | Version impact |
|---|---|---|
| P-02 | Report per-scenario profit; decide with the owner policy whether the profit floor applies to the target scenario | engine-0.3.0 |
| P-03 | Decide whether the customer delay and haircut should touch other orders' receipts; if not, limit them to `scope == "order"` | engine-0.3.0 |
| P-04 | Round the concession bps with the single half-up rule, or document the truncation as intended | engine-0.3.0 if changed |
| P-07, P-09 | Remove the dead certainty branch; skip zero-amount receipts in the schedule | no output change for P-07; P-09 changes `events`. **engine-0.6.0:** explicit payment plans create no zero receipt or zero/missing cost event; legacy inputs unchanged |
| P-08 | Document overrun-on-surcharge, or exclude the surcharge from overrun. **Done in engine-0.7.0 (Q9):** the surcharge is a separate fixed event and never overrun; no golden changed ([handoff](ENGINE-0.7.0-HANDOFF.md)) | engine-0.7.0 |
| P-10 | Align the mock with the required `deposit_lead_days`, or remove it with P-11 | none |
| P-13 | Fill `SensitivityResult.profit_minor` from the engine runs or drop the field | contract |
| M-01 (EN-06) | Cancellation scenario with the inputs in the methodology, section 7 | engine-0.3.0 |
| M-02 (EN-07) | Cheque-dishonour scenario with the inputs in the methodology, section 7 | engine-0.3.0 |
| M-06 | Link payments and cheque status (BE-10) to baseline events | contract |

## Suggested order

| When | Items |
|---|---|
| Before 30 Nov | EN-08 agreement; P-05 contract fields; P-01 step 1; P-12 within BE-09 |
| Before 16 Dec | P-06; P-02 and P-03 decisions; EN-06 and EN-07 as `engine-0.3.0`; P-01 step 2 if needed |
| After | P-11 step 2 and the remaining low-severity items |
