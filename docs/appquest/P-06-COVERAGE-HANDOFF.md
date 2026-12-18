# P-06 cash-record coverage: engine-0.5.0 and integration handoff

**From:** Samprity (Financial Engine). **Date:** 2026-12-03. **Branch:** `dev/financial-ai`
(not merged, not pushed). **Engine:** `engine-0.5.0` in `backend/orderfit_mobile/engine/`.
**Plan item:** [FINANCIAL-ISSUES-PLAN.md](../archive/appquest/FINANCIAL-ISSUES-PLAN.md), P-06.

> **Release blocker.** engine-0.5.0 withholds every verdict until the owner has confirmed
> or acknowledged the cash records. The mobile backend does not pass that information to the
> engine yet, so merging this engine alone would turn every live evaluation and what-if into
> `NEEDS_INPUT`, with no way for the owner to fix it. Do not merge or deploy engine-0.5.0
> until Pantha's steps 1–4 and Tayeb's steps 1–3 below are ready in the same release. See
> [Release plan](#release-plan).

## 1. What was wrong

| Case (sample order OF-01) | engine-0.4.0 verdict | Warning reaching the app |
|---|---|---|
| Complete cash records | accept as offered, safe | none |
| **No cash records at all** | **accept as offered, safe** | **none** (the engine check crashed on an empty list and was skipped) |
| **Records ending 30 Nov 2026** | **accept as offered, safe** | **none** (the engine raised `W-BASELINE-COVERAGE` in `flags`; the mobile mapping never passes `flags` on) |

The engine treated anything not recorded as zero and published an unqualified verdict.

## 2. New rules (engine-0.5.0)

**Required-through date.** The latest date the verdict depends on, across base, downside
and severe, for the order as offered **and** for the recommended plan:

- customer advance and final receipts, with each scenario's receipt delay;
- supplier payments, with any extension in the plan;
- financing draws, fees and repayments;
- every recorded or hypothetical cheque-dishonour date (reversal, recoveries, charges);
- every recorded or hypothetical cancellation flow date (refunds, charges, compensation, resale).

Excluded: the separate receipt-delay tolerance scan (`scan_days`, up to 90 days), and the
business's own baseline entries, which cannot prove their own completeness.

**Coverage statements** (new optional engine input, owner-made, stored by the backend):

```json
"baseline_coverage": {
  "complete_through": "2027-01-31",          // all obligations and receipts recorded up to here
  "gap_acknowledged_through": "2027-02-28"   // owner accepts records may be incomplete up to here
}
```

Both fields are optional ISO dates (2000–2100). `complete_through` with zero baseline
events is how a business confirms it genuinely has no future obligations. The latest cash
entry is reported as an **estimate** and never authorises a verdict.

**Statuses** (`Result.diagnostics["coverage"]["status"]`):

| Status | When | Published decision | `decision_status` | Reason code (first escalation) |
|---|---|---|---|---|
| `complete` | `complete_through` ≥ required date | calculated decision | `final` | none |
| `acknowledged_gap` | not complete, `gap_acknowledged_through` ≥ required date | calculated decision | `qualified` | `E-COVERAGE-ACKNOWLEDGED` |
| `incomplete` | `complete_through` < required date, no sufficient acknowledgement | `needs_input` | `withheld` | `E-BASELINE-COVERAGE` |
| `unverified` | entries exist, nothing confirmed, no sufficient acknowledgement | `needs_input` | `withheld` | `E-COVERAGE-UNVERIFIED` |
| `missing` | no entries on or after the opening date, nothing confirmed or acknowledged | `needs_input` | `withheld` | `E-NO-BASELINE-DATA` |

Acknowledgements are date-specific. If a what-if, extension, cancellation or cheque recovery
moves the required date past `gap_acknowledged_through`, the verdict is withheld again.

**Calculated findings stay visible.** The cash simulation is unchanged. When a verdict is
withheld the engine still returns every option, scenario, series, alert and escalation, plus:

- `diagnostics.calculated_decision` and `diagnostics.calculated_recommended`: the verdict the
  figures support. A known shortfall stays a known shortfall
  (for example `calculated_decision: "decline_or_renegotiate"`);
- `diagnostics.decision_status`: `final`, `qualified` or `withheld`;
- `diagnostics.coverage`: `status`, `blocking`, `basis` (`confirmed`, `estimated` or `none`),
  `required_through`, `required_by` (the event that sets the date), `covered_through`
  (confirmed only), `acknowledged_through`, `estimated_through`, `estimated_gap_days` and
  `gap_days` (days from the confirmed date, or from the opening date if nothing is confirmed,
  to the required date).

**Calculated risk finding versus final decision.** The calculated decision answers "what do
the recorded figures say?". The published decision answers "may the app present that as the
answer?". With incomplete records a shortfall the recorded figures already show is real,
but more missing obligations could make it worse and missing receipts could improve it, so
neither a safe nor an unsafe verdict is final until the records are confirmed or the gap is
acknowledged.

**AI.** The what-if assistant cannot confirm or acknowledge coverage: it has no change kind
for it, the snapshot it receives is never modified, and a what-if on unconfirmed records
returns `failed` with `NEEDS_INPUT` and the engine's coverage message.

### Worked example (sample order OF-01, opening date 2 Nov 2026)

Order date 2 Nov + 41 payment days = 13 Dec; + 15 days (downside) = 28 Dec; + 45 days
(severe) = **27 Jan 2027 required**.

| Coverage statement | Status | Published | Gap |
|---|---|---|---|
| none (records run to 30 Mar 2027) | `unverified` | `needs_input` (calculated: accept as offered) | 86 days, nothing confirmed |
| confirmed through 31 Jan 2027 | `complete` | accept as offered | 0 |
| confirmed through 26 Jan 2027 | `incomplete` | `needs_input` | 1 day |
| confirmed 30 Nov 2026 + acknowledged through 27 Jan 2027 | `acknowledged_gap` | accept as offered, qualified | 58 days |
| no records, nothing stated | `missing` | `needs_input` | 86 days |
| no records, confirmed none through 1 Feb 2027 | `complete` | accept as offered | 0 |

## 3. Compatibility and intentional changes

- Inputs without coverage statements keep the same input hash; the field is omitted when null.
- Every cash figure, option, series, event, tolerance and work count is unchanged.
  `tests/engine/check_legacy_equivalence.py` (run with `PYTHONPATH=../backend_legacy`):
  **26 of 26** reference and audit inputs are identical to engine-0.2.1 after removing only
  the calculator version, the null dishonour and cancellation fields, and the coverage gate.
- **Intentional verdict changes**, measured on the same 26 inputs with no coverage statement:
  every verdict is withheld. 15 positive verdicts (`accept_as_is` or `accept_with_changes`)
  and 6 declines become `needs_input` with the original verdict in `calculated_decision`.
  The 5 inputs that already stop earlier (needs input, data conflict, unsupported) do not
  change. None of the 26 contains a coverage statement, so none stays final; the 4 cases
  that already carried `W-BASELINE-COVERAGE` (OF-09, OF-13, PX-01, RINA) are not special.
- Cheque-dishonour and cancellation fixtures without a statement are withheld the same way
  (tested for D6f and D6h); with records confirmed, all their existing checks pass unchanged.
- The empty-baseline case now also raises `W-BASELINE-COVERAGE` in `flags`.
- The engine's own re-runs (value of information, assumption sensitivity) compare calculated
  decisions and are not affected by the gate.

## 4. Pantha: backend integration (required before release)

1. **Pass the statements to the engine.** In `services/evaluations.py::_to_engine_input`, map
   the snapshot's coverage statement to `EngineInput.baseline_coverage`. Simulated locally,
   with an owner confirmation on the sample snapshot, all 26 what-if tests and your 20
   `test_engine_compute` / `test_cash_and_verdict_accuracy` tests pass again.
2. **Store the statements** with the confirmed snapshot (they are inputs, so a change makes a
   new revision): `complete_through`, `gap_acknowledged_through`, who stated each, when, and
   an optional note. Keep them in the audit trail. Decide which roles may confirm or
   acknowledge (suggest: owner or an authorised manager, never the AI, never a viewer).
3. **Ask before the owner relies on it.** The required date depends on the evaluated plans,
   so it comes from an evaluation: read `diagnostics.coverage` and raise a blocking review
   finding with your existing `resolution="acknowledge_coverage"`, showing `required_through`,
   `gap_days` and `estimated_through`. If you need the date before confirmation, ask me for a
   standalone engine helper rather than recomputing it.
4. **Withheld results need a contract change (shared, joint PR).** Today a `needs_input`
   result becomes `EvaluationNonVerdictError(code="NEEDS_INPUT", message=...)` and every
   figure is dropped. The message alone carries the coverage text (the coverage escalation is
   always first), but the calculated findings are lost. Proposed: persist withheld evaluations
   with the full figures and add to `EvaluationView`:

   ```text
   decision_status: "final" | "qualified" | "withheld"
   calculated_decision: same enum as decision
   coverage: { status, basis, required_through, required_by, covered_through,
               acknowledged_through, estimated_through, gap_days, estimated_gap_days }
   ```

   `risk_level` must not read `safe` unless `decision_status == "final"`. While steps 1–3 are
   missing, step 4 alone does not unblock anyone.
5. **Pass engine `flags` through as `alerts`** (separate existing bug): the mapper reads only
   `diagnostics["alerts"]`, so `W-BASELINE-COVERAGE` and the duplicate-cost warning never
   reach the API.
6. Do not mark missing certainty as `confirmed` by default (P-07, separate).

## 5. Tayeb: what the app must show (required before release)

1. **Withheld verdict** (`NEEDS_INPUT` with a coverage code, or `decision_status: withheld`
   once step 4 lands): show "We can't give a final answer yet: your cash records are
   confirmed only through {covered_through or 'no date'}; this order depends on {required_through}."
   Offer **Add missing cash entries**, **Confirm my records are complete through
   {required_through}** and **Accept the gap through {required_through}** (the last two only
   for roles Pantha allows). Keep any calculated shortfall visible ("With the records you
   entered, cash falls short on …").
2. **Qualified verdict** (`E-COVERAGE-ACKNOWLEDGED`): next to every verdict (order screen,
   what-if, approval) show "Based on incomplete cash records, confirmed through X, needed
   through Y." Never show it as an unconditional "Safe".
3. **Show `alerts`** at all: no live screen displays them today.
4. What-if `failed` with `NEEDS_INPUT`: show the coverage message; offer the same actions.

## 6. Sazid: verification

- Engine and AI suites; `check_legacy_equivalence.py`; reference calculator check.
- End to end, once steps above are merged: an owner with no records cannot see "Safe";
  confirming or acknowledging through the shown date gives a final or qualified verdict; a
  what-if that moves the date asks again; roles that may not confirm cannot.
- The PostgreSQL evaluation tests (59 skipped here without Docker) were not run against
  engine-0.5.0 and must be, together with Pantha's change.

## Release plan

Merge engine-0.5.0 only together with Pantha's steps 1–4 and Tayeb's steps 1–3. There is no
silent warning-only fallback. If the integration cannot be ready, the options are:

| Option | Effect | Needs |
|---|---|---|
| **A. Hold** (recommended) | Production stays on engine-0.4.0 (known P-06 bug) until the full flow is ready | nothing |
| B. Ship engine-0.5.0 with the flow but without step 4 | Withheld results show only the coverage message, no figures | your explicit approval; Tayeb shows the message |
| C. Ship an engine-0.5.0 with a reviewed, visible report-only switch | Verdicts publish with the coverage reason code; nothing is withheld | a separate reviewed change and your approval; not implemented |

## Changed files

| File | Change |
|---|---|
| `backend/orderfit_mobile/engine/coverage.py` | New: required-through date, statuses, reason codes |
| `backend/orderfit_mobile/engine/models.py` | `BaselineCoverage`; optional `EngineInput.baseline_coverage` |
| `backend/orderfit_mobile/engine/analyse.py` | Applies the gate; keeps calculated decision; reuses the recommended plan's scan when withheld; version `engine-0.5.0` |
| `backend/orderfit_mobile/engine/diagnostics.py` | Empty-baseline warning; re-runs skip the gate |
| `backend/tests/engine/test_coverage.py` | New: 32 hand-calculated coverage tests |
| `backend/tests/agent/test_coverage_boundaries.py` | New: 11 AI tests (English, Banglish, Bangla; no AI acknowledgement) |
| `backend/tests/engine/coverage_assumption.py` | New: the one named test assumption for pre-0.5.0 inputs |
| `backend/tests/engine/reference_adapter.py`, `test_reference.py`, `test_independent.py`, `test_dishonour.py`, `test_cancellation.py` | Use the named assumption; version checks to 0.5.0; goldens also assert a final verdict |
| `backend/tests/engine/check_legacy_equivalence.py` | Runs without coverage statements and removes exactly the coverage gate |
