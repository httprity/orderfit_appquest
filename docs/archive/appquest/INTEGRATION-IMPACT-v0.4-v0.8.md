# Integration impact of engine v0.4.0 – v0.8.0

> Superseded for day-to-day use by the consolidated [Integration guide](../../appquest/INTEGRATION-GUIDE.md). Kept as the assessment record.

Status: read-only assessment, 2026-12-04. Author: Financial Engine & AI.
Scope: what Pantha (backend) and Tayeb (mobile) must, should and may change to use engine
0.4.0–0.8.0. No backend or mobile code was changed for this report.

Evidence: the current checkout of `dev/financial-ai` (engine 0.8.0, uncommitted), the backend
in `backend/orderfit_mobile/` (migrations 0001–0030) and the app in `mobile/src/`. Every effort
estimate below cites the files it depends on.

---

## 1. Summary

**One change is mandatory. The rest of the backend and app keep working as they are.**

| | Today (engine 0.8.0 with the current backend) |
|---|---|
| What breaks | Every live order evaluation. The P-06 coverage gate (0.5.0) withholds the verdict because the mapper never sends `baseline_coverage`. The evaluation fails with `NEEDS_INPUT` / `E-COVERAGE-UNVERIFIED`. Reproduced now: 15 of the 34 tests in `tests/agent/test_whatif_engine.py` and `tests/test_engine_compute.py` fail. |
| Smallest fix | A source for an owner-stated "records complete through" date, plus a few lines in `_to_engine_input` that pass it to the engine. With that one field simulated, the same 34 tests pass 34/34, re-run today on 0.8.0. |
| What stays unchanged | The snapshot, evaluation, what-if, bundle, acceptance, settlement, cheque, cancellation and decision-report flows. The `EvaluationView` contract and every mobile screen. |
| What is new and optional | Order fitting on the server (it would replace the app's mock), Safe/Adjust/Review/Unsafe states, baseline cash forecast, plan discovery, provenance checks. |
| What not to integrate | Engine `BusinessLedger` / `reconcile` / `compose`. The backend already owns an equivalent ledger (section 3). Adopting the engine's would duplicate it. |

**Effort, if the recommended path is taken:**
- **Mandatory:** Pantha 1.5–2.5 days; Tayeb 0.5–1 day.
- **Recommended safety follow-up:** Pantha 0.5 day; Tayeb none.
- **Optional features:** listed separately in section 9.

---

## 2. Original vs current integration architecture

**Original (engine ≤ 0.3.0), still the backend's design:**

```
mobile ──► routes/orders  ──► services/orders._resolve_review ──► _SnapshotCandidate
                                   (obligations − settlements, postings ≥ opening date,
                                    opening reconciliation, cheques, cancellations)
          confirm ──► mobile.input_snapshot (hashed, immutable, acknowledged warnings)
          evaluate ──► services/evaluations.compute_order_evaluation(snapshot_payload)
                          _to_engine_input ──► engine.analyse ──► Result
                          Result.decision / catalogue / series / diagnostics.minimum_change
                          ──► ComputedEvaluation ──► mobile.evaluation ──► EvaluationView
```

**Current engine (0.8.0)** keeps the same entry point and `Result` shape. Each later version
added optional inputs and outputs:

| Version | Added | Input | Output | Default when the backend sends nothing new |
|---|---|---|---|---|
| 0.4.0 EN-06 | Cancellations | `known_cancellations`, scenario cancellations | events, alerts | **Already mapped** by the backend (`known_cancellations`) |
| 0.5.0 P-06 | Coverage gate | `baseline_coverage` | `diagnostics.coverage`, `decision_status`, `calculated_decision` | **Verdict withheld.** This is the one breaking change, and it is intended. |
| 0.6.0 | Payment plan, missing vs zero cost, `BusinessPolicy`, `assessment`, `evaluate_plan` | `order.payment_plan`, `Cost.amount_minor=None`, `policy` | `Result.assessment` | Legacy terms derive the plan; no policy means no limit; `assessment` is extra |
| 0.7.0 | Exact minimum advance, plan adjustments, P-08 surcharge, hypothetical financing, cash schedule | `PlanAdjustments`, `hypothetical_financing` | `MinimumAdvance`, `PlanAssessment` | Unused unless called |
| 0.8.0 | Cost exposure, `LinkedPayment`, provenance checks, ledger/compose, forecast, stamp/freshness, `recommend_plans` | `Cost.overrun_exposure`/`paid`, event `origin`/`source_id`/`order_id`, `EngineInput.order_id`/`source_revisions` | `assessment.alternative_source`, new condition codes | Defaults reproduce 0.7.0 numbers. Input hashes are unchanged (`exclude_none`). Legacy equivalence 26/26. |

The engine stayed backward compatible for every caller except at P-06. That gate was approved
as a financial safeguard: a verdict must not rely on cash records nobody has confirmed. It
stays.

---

## 3. What the backend already does that engine 0.8.0 also offers

Phase 3 built `ledger.py` / `compose.py`. Reading the backend shows it already implements the
same semantics in SQL and services:

| Engine 0.8.0 concept | Backend implementation (unchanged) | Equivalent? |
|---|---|---|
| Open balance = amount − settlements | `services/orders.py` obligation query: `SUM(mobile.settlement.delta_minor)`, outstanding = amount − settled | Yes |
| Opening cash at a cut-off; actuals before it are reconciled, actuals from it are events | `opening_reconciliation.read_opening_reconciliation` (postings `< cutoff`, dispositions) and the `cash_posting WHERE effective_date >= as_of` events | Yes |
| No double count of settled cash | A settlement posting dated on or after the opening date enters as an actual event, and the same settlement reduces the obligation's outstanding amount. Cash and the remaining receivable together still equal the original amount. | Checked: no double count |
| Conservative overdue rule | `obligation_forecast.obligation_forecast` (overdue outflow becomes immediate, overdue inflow becomes unscheduled) | Yes, the same rule |
| Freshness / stale inputs | `financial_revision`, snapshot hash, `snapshot_forecast_is_current`, `is_stale` | Yes. Engine `stamp`/`freshness` is not needed. |
| Accepted-order linkage | `obligation.accepted_order_id`, created by `order_acceptance.py` | Yes |
| Re-evaluating an accepted order without counting it twice | Not possible today: `orders.py` refuses with `ORDER_ALREADY_ACCEPTED` before any snapshot | Not needed now |
| Future-dated actual cash | `FUTURE_ACTUAL_CASH_POSTING` finding, `validate_actual_cash_date` | Yes |

**Conclusion:** the engine ledger is a reference implementation and a test oracle. It is not an
integration requirement. Do not ask Pantha to route data through `BusinessLedger`.

---

## 4. Backend functionality that stays unchanged

These parts work with engine 0.8.0 without edits once M1 (section 6) lands:

- `services/orders.py`: review, findings, snapshot candidate, confirm and acknowledgements
  (one new field is added in M1).
- `services/evaluations.py`: `compute_order_evaluation`. The mapping of `decision`, `catalogue`,
  `series`, `diagnostics.escalations/alerts/minimum_change` to `ComputedEvaluation` is
  unchanged. `minimum_change` is still produced (`analyse.py:248`).
- `agent/` what-if: it uses the same compute boundary.
- `services/whatifs.py`, `bundles.py`, `order_acceptance.py`, `decision_reports.py`
  (`engine_version` is a free string).
- Settlements, cash entries, cheques (EN-07), cancellations (EN-06), opening reconciliation,
  obligation dates, Applink, Pro features.
- All 30 migrations and all routes.

New engine output that the backend ignores safely:
- `Result.assessment`;
- `diagnostics.coverage`, `decision_status` and `calculated_decision`;
- new condition codes such as `COST_OVERRUN_EXPOSURE_ASSUMED`, which appear in `assessment`
  only, not in `diagnostics.alerts`.

## 5. Mobile functionality that stays unchanged

- The order draft, review and confirm flow (`StandaloneOrderDraft.tsx`). Its confirm button
  already acknowledges **every** non-blocking finding (`hooks.ts:887`,
  `StandaloneOrderDraft.tsx:1180`), so a new coverage warning needs no new UI.
- The evaluation result, series and counter-terms screens (`deals/[id]/index.tsx`,
  `negotiate.tsx`, `approve.tsx`, `CashResult.tsx`): the `EvaluationView` contract does not change.
- The assumptions list (`StandaloneOrderDraft.tsx:508,1066`) already renders whatever the
  backend appends. Section 7 (R1) uses it to show a qualified verdict without app changes.
- Failure display: a withheld evaluation already shows `evalFailed: <engine message>`
  (`StandaloneOrderDraft.tsx:873`). That message explains what to do.
- Cash, cheques, settlements, Applink and Plan screens.

---

## 6. Mandatory change

### M1. Give the engine an owner-stated coverage date (P-06)

**Why.** `_to_engine_input` sends no `baseline_coverage`, so every live evaluation is withheld.
The engine must not invent this date: the latest cash entry is only an estimate (see
`coverage.py`). Defaulting to a far-future date would silently undo the safeguard.

**Recommended design** (reuses existing patterns, one small migration):

1. **DB (Pantha), migration `0031`:** add two nullable columns to `mobile.business`, next to the
   opening cash fields it already holds:
   - `records_complete_through date NULL`: "every receipt and payment up to this date is
     recorded";
   - `records_gap_acknowledged_through date NULL`: "I accept that records may be incomplete
     up to this date".

   A change to either column bumps `financial_revision`, as opening cash does. That makes
   existing snapshots stale through the mechanism that already exists. No new table is needed.
2. **Contract and service (Pantha):** add an optional `records_coverage` block to
   `contracts/cash_settings.py` `CashSettingsInput`/`CashSettingsView`, and handle it in
   `services/cash_settings.py`. This is the same shape as `opening_cash` and `reserve_policy`
   today.
3. **Review (Pantha):** in `_resolve_review`, add
   `baseline_coverage = {complete_through, gap_acknowledged_through}` to `_SnapshotCandidate`.
   It is then hashed and frozen in the confirmed snapshot. Optionally add a non-blocking finding
   `CASH_RECORDS_NOT_CONFIRMED` (resolution `acknowledge_coverage`) when both columns are null.
4. **Mapper (Pantha):** about five lines in `_to_engine_input`:

```python
# services/evaluations.py, inside _to_engine_input(snapshot_payload)
cov = snapshot_payload.get("baseline_coverage") or {}
engine_kwargs["baseline_coverage"] = BaselineCoverage(
    complete_through=cov.get("complete_through"),
    gap_acknowledged_through=cov.get("gap_acknowledged_through"),
)
# Nothing stated: the engine withholds with an explanatory message.
# That is correct and already surfaces as EvaluationNonVerdictError("NEEDS_INPUT").
```

5. **Mobile (Tayeb):** one optional date field, "My cash records are complete through", on the
   existing cash settings screen. The acknowledgement field can wait for phase B (below).

**Phasing that keeps it small:**
- **Phase A, mandatory:** `records_complete_through` only. Verdicts are then either `final`
  (the date covers the requirement) or withheld with an exact message, for example "records are
  confirmed only through 2026-11-02 … needed through 2027-01-27 (86 days not covered)".
  Phase A never shows a qualified verdict, so it needs no new labels.
- **Phase B, optional:** the acknowledgement column, which produces `qualified` verdicts. Ship
  it only together with R1, so the qualification is visible.

**Tests Pantha must update:** the 15 failing tests. Give their snapshot fixture
`baseline_coverage: {"complete_through": "<a date ≥ the order horizon>"}`. Then add one test per
state using the fixtures in section 10.3. The simulated plugin I used for verification, which
adds coverage in `_to_engine_input`, is the reference: 34/34 pass.

**Things that must not be done to simplify M1:**
- defaulting `complete_through` to today, to the latest posting or to a far-future date;
- letting the AI set or acknowledge coverage. `tests/agent/test_coverage_boundaries.py` already
  guards this and must stay.

---

## 7. Recommended, not blocking

### R1. Make a qualified or withheld verdict visible without changing the contract (Pantha, about 0.5 day)

In `compute_order_evaluation`, after `analyse`:
- If `diagnostics.decision_status == "qualified"`, append the engine's
  `E-COVERAGE-ACKNOWLEDGED` message to `assumptions`. The app already renders assumptions, and
  the code is already in `reason_codes` through `escalations`.
- When withheld, keep raising `EvaluationNonVerdictError`. Optionally put
  `diagnostics.calculated_decision` in the failure detail, so a proven shortfall is not hidden
  behind "needs input".

This is mandatory if phase B ships. Otherwise a qualified "accept" looks final.

**Later, additive contract change (needs team agreement):** add optional `decision_status`,
`coverage` and `assessment` fields to `EvaluationView`. Old clients ignore them.

### R2. Missing versus zero supplier cost (Pantha, about 0.5 day; product decision first)

Today `_to_engine_input` sends a cost only when `supplier_cost` is present. An order with no
cost entered is evaluated as if the cost were zero. Since 0.6.0 the engine can represent
"amount not entered" (`Cost.amount=None`). That withholds the verdict with
`E-MISSING-COST` instead of over-stating safety. This needs an explicit "cost unknown" state in
the order draft. It is not required for M1.

### R3. Provenance fields on events (Pantha, about 0.5 day)

Optionally set:
- `origin` (engine `EventOrigin`): `actual_transaction` for `cp:` postings;
  `expected_receipt` / `expected_payment` for open obligations (by direction);
  `order_commitment` for an obligation created by accepting an order (`accepted_order_id`).
  *(Corrected: an earlier draft said `actual` / `obligation`, which the engine rejects.)*
- `source_id`: the database id;
- `order_id`: `accepted_order_id`.

This turns on the engine's duplicate-source, counted-twice and over-allocation checks as a
second line of defence. Identifiers are already unique (`cp:` prefix), and hashes for inputs
without these fields are unchanged.

---

## 8. Optional new functionality (not needed for 0.8.0 to work)

| # | Feature | Engine API | Backend work | Mobile work | Notes |
|---|---|---|---|---|---|
| O1 | **Order fitting on the server**: minimum advance, then evaluate a chosen plan | `minimum_advance`, `evaluate_plan`, `PlanAdjustments` | New route and service, plus an advance-policy store (migration) mapped to `BusinessPolicy.max_advance_bps` | Replace the mock calls in `hooks.ts:1005–1160` (`orderFittingAvailable = isMock`) | The largest benefit: the app already has the full UI (`OrderFitting.tsx`, 552 lines) running on a mock engine (`mock/order-fitting.ts`). **Contract decision needed:** the mock's actions `stage_production`, `work_milestone` and `collect_receivable` have no engine equivalent and the engine does not model them. Live mode would offer the advance amount and date, remaining term, supplier extension/dates/charges and financing. |
| O2 | Safe / Adjust / Review / Unsafe and the reason | `Result.assessment` | Copy it into optional `EvaluationView` fields | Optional badge | Additive |
| O3 | Business cash outlook (30 to 366 days) | `forecast_baseline` | One endpoint. It can feed the engine from the backend's existing snapshot data, without the engine ledger. | New Home or Cash card | New feature |
| O4 | Plan discovery across supplier and financing options | `recommend_plans` | Only with stored supplier and financing options, which do not exist yet | Results list | Needs data the app does not collect |
| O5 | Re-evaluating accepted orders | `compose.reevaluation_input` | Product decision: currently forbidden by design | n/a | Do not build now |
| O6 | Engine ledger, compose, stamp | `ledger`, `compose`, `revision` | **Not recommended**: duplicates section 3 | n/a | Keep as a test oracle |

---

## 9. Changes by owner and priority

### Backend (Pantha)

| ID | Priority | Files | Effort |
|---|---|---|---|
| M1 | **Mandatory** | `migrations/versions/0031_*.py` (new); `contracts/cash_settings.py`; `services/cash_settings.py`; `services/orders.py` (candidate field and optional finding); `services/evaluations.py` (`_to_engine_input`); the fixtures behind the 15 failing tests | **1.5–2.5 days**: the migration follows 0019's pattern, the service mirrors the `opening_cash` handling, the mapper change is about 5 lines and the tests mostly need fixture edits |
| R1 | Recommended (mandatory with phase B) | `services/evaluations.py` | 0.5 day |
| R2 | Optional, after a product decision | `services/evaluations.py`, order draft contract | 0.5–1 day |
| R3 | Optional | `services/evaluations.py` | 0.5 day |
| O1 | Optional feature | New `routes/fitting.py`, `services/fitting.py`, advance-policy migration | 3–5 days |
| O2 | Optional | `contracts/evaluations.py`, `services/evaluations.py` | 0.5 day |
| O3 | Optional feature | New endpoint | 1.5–2.5 days |

### Database

- **Mandatory:** one migration, two nullable columns on `mobile.business` (M1). No data
  backfill: null means "not stated", and the engine withholds honestly.
- **Optional:** an advance-policy store for O1. Today that policy exists only in the app's mock
  store (`mock/policy-store`).
- No change to snapshot, evaluation, settlement, cheque or cancellation tables.
  `input_snapshot.payload` is jsonb, so the new candidate field needs no column.

### Mobile (Tayeb)

| ID | Priority | Files | Effort |
|---|---|---|---|
| M1 | **Mandatory** (phase A) | `app/(app)/(tabs)/cash.tsx` or the cash settings sheet: one date field. `lib/api/orderfit.ts`: types regenerated from OpenAPI. `lib/i18n.tsx`: EN and BN strings | **0.5–1 day** |
| R1 | None | The assumptions list already renders | 0 |
| O1 | Optional feature | `lib/api/hooks.ts` fitting hooks (live branch), `OrderFitting.tsx` (hide unsupported actions) | 2–4 days, depending on the action-kind decision |
| O2 | Optional | A badge on the result card | 0.5 day |

---

## 10. Ready-to-use material

### 10.1 Snapshot to engine mapping (additions only)

| Snapshot payload (new) | EngineInput | Rule |
|---|---|---|
| `baseline_coverage.complete_through` (date or null) | `baseline_coverage.complete_through` | Copy. Never default. |
| `baseline_coverage.gap_acknowledged_through` (date or null) | `baseline_coverage.gap_acknowledged_through` | Copy (phase B) |
| *(R3)* `cash_postings[].id` | `baseline_events[cp:id].origin="actual_transaction"`, `source_id=id` | Optional |
| *(R3)* `obligations[].id`, `accepted_order_id` | `origin="expected_receipt"`/`"expected_payment"` (or `"order_commitment"` when `accepted_order_id` is set), `source_id`, `order_id` | Optional |
| *(R2)* order cost flagged unknown | `Cost(amount=None)` | After a product decision |

Everything else in `_to_engine_input` stays as it is.

### 10.2 Real engine outputs (OF-01 snapshot through the current mapper, engine 0.8.0)

Generated today with the backend's own `_to_engine_input` on the `test_engine_compute.py`
fixture, `as_of` 2026-11-02:

| `baseline_coverage` sent | `decision` | `decision_status` | `coverage.status` | First escalation | `assessment.product_state` |
|---|---|---|---|---|---|
| none (today) | `needs_input` | withheld | unverified | `E-COVERAGE-UNVERIFIED` | Review |
| `complete_through: 2026-11-02` | `needs_input` | withheld | incomplete | `E-BASELINE-COVERAGE` (86 days not covered, needed through 2027-01-27) | Review |
| `gap_acknowledged_through: 2100-12-31` | `accept_as_is` | **qualified** | acknowledged_gap | `E-COVERAGE-ACKNOWLEDGED` ("not a guarantee of safety") | Safe (qualified) |
| `complete_through: 2100-12-31` | `accept_as_is` | final | complete | none | Safe |

In every row, `calculated_decision` is `accept_as_is`: the calculation itself is identical, and
only publication of the verdict changes.

Example `diagnostics.coverage` (withheld, short confirmation):

```json
{
  "status": "incomplete", "blocking": true, "basis": "confirmed",
  "required_through": "2027-01-27",
  "required_by": "order_final_receipt (accept_as_is, severe)",
  "covered_through": "2026-11-02", "acknowledged_through": null,
  "estimated_through": "2027-03-30", "gap_days": 86
}
```

Example cash settings request (M1):

```json
PATCH /businesses/{b}/cash-settings
{ "expected_financial_revision": 7,
  "records_coverage": { "complete_through": "2027-03-31" } }
```

### 10.3 Test fixtures Pantha can copy

```python
# tests/test_engine_compute.py, beside _load_of01_snapshot_payload()
COVERAGE_CASES = [
    ({}, "needs_input", "NEEDS_INPUT"),                                 # nothing stated
    ({"complete_through": "2026-11-02"}, "needs_input", "NEEDS_INPUT"), # too short
    ({"complete_through": "2027-01-27"}, "accept_as_is", None),         # exactly enough
    ({"complete_through": "2027-01-26"}, "needs_input", "NEEDS_INPUT"), # one day short
]

@pytest.mark.parametrize("cov,decision,error", COVERAGE_CASES)
def test_coverage_gate_via_snapshot(cov, decision, error):
    payload = {**_load_of01_snapshot_payload(), "baseline_coverage": cov}
    if error:
        with pytest.raises(EvaluationNonVerdictError) as exc:
            compute_order_evaluation(payload)
        assert exc.value.code == error
    else:
        assert compute_order_evaluation(payload).decision == decision
```

The 2027-01-27 boundary comes from `diagnostics.coverage.required_through` for this fixture
(the severe-scenario final receipt), so the third and fourth cases pin the gate to the day.

Also needed:
- an authorization test: only a role that can manage cash may set `records_coverage`, reusing
  the opening-cash test pattern;
- a staleness test: changing the date bumps `financial_revision` and marks the live evaluation
  stale.

---

## 11. Work I can take on from the engine side (after your review; engine scope only)

1. **`required_coverage(engine_input) -> {required_through, required_by}`**: a public helper,
   so the review screen can say "your result depends on records through 27 Jan 2027" before the
   owner confirms. That avoids a round trip that ends in a withheld result. It touches the
   engine only.
2. **`evaluation_summary(result)`**: a pure function returning the view-ready fields
   (`decision_status`, `coverage`, `assessment`, qualified assumption text). Pantha copies its
   output instead of parsing `diagnostics`, which makes R1 and O2 nearly free.
3. **A fitting adapter for O1**: a pure engine function that maps `minimum_advance` and
   `evaluate_plan` output into the shape the app's `FitResult` already uses, for the supported
   action kinds only. Pantha's route then becomes a thin wrapper.
4. **Golden fixtures**: freeze the four coverage states above as JSON under
   `tests/engine/fixtures/` so backend tests compare against them.

---

## 12. Risks and open decisions

| Item | Owner | Note |
|---|---|---|
| Who may set `records_complete_through`, and how the screen words it | Team / product | It is an owner statement. The wording should make clear it is not automatic. |
| Shipping phase B (acknowledged gaps) | Team | Only with R1 visible in the app |
| Order-fitting actions the engine does not model | Team (Tayeb, Samprity) | Decide before O1: drop them in live mode, or extend the engine (a new engine phase) |
| Additive `EvaluationView` fields (R1 later, O2) | Pantha, Tayeb | Shared contract: needs agreement |
| Engine 0.8.0 is uncommitted on `dev/financial-ai` | Samprity | The backend cannot integrate against it until it is committed and merged as the team decides |

**Checks run for this report:**
- the integration tests with the current mapper: 15 failed, 19 passed;
- the same tests with only coverage added: 34/34;
- the coverage-state outputs in 10.2, generated from the current engine.

Not run: Docker or database tests, mobile typecheck (no mobile code changed).
