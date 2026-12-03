# OrderFit integration guide (engine 0.8.0, Ask OrderFit v2)

**Audience:** Pantha (backend), Tayeb (mobile), Sazid (deployment).
**Owner:** Samprity (Financial Engine & AI).
**Status:** draft for review. Nothing here has been merged into `services/`, `api/`,
migrations, the mobile app or the deployment.

This is the one document to integrate from. It replaces day-to-day use of the version-specific
handoffs (`P-06-COVERAGE-HANDOFF.md`, `ENGINE-0.6.0/0.7.0/0.8.0-HANDOFF.md`,
`INTEGRATION-IMPACT-v0.4-v0.8.md`). Those remain the record of why each rule exists.

Everything new is **additive**. Today's backend keeps working unchanged, except that every
evaluation is withheld until step M1 (P-06) is done. That withholding is deliberate and must
not be bypassed.

---

## 1. Ownership and the integration boundary

| Concern | Owner | Source of truth |
|---|---|---|
| Cash postings, obligations, settlements, opening balance, revisions, order lifecycle, acceptance | Backend (Pantha) | `mobile.*` tables and `services/` |
| Which records go into an evaluation (the confirmed snapshot) | Backend | `_resolve_review` → confirmed snapshot |
| Mapping a snapshot to `EngineInput` | Backend | `services/evaluations._to_engine_input` |
| Every financial figure, verdict, coverage rule, plan evaluation, minimum advance | Engine | `orderfit_mobile/engine` (pure, no I/O) |
| Reading a question, validating its values, rendering answers | AI | `orderfit_mobile/agent` |
| Screens | Mobile (Tayeb) | renders engine/AI responses; computes nothing |

The engine 0.8.0 ledger (`engine/ledger.py`) is a **reference and test tool only**. Do not run it
in production beside Pantha's ledger. There is exactly one production ledger.

### Exactly-once rule for actuals and settlements

The backend already does this correctly (verified in the impact assessment, section 3). Keep it:

1. A posting dated **before** the evaluation date is already in the opening balance. It is
   never also a baseline event.
2. A posting dated **on or after** the evaluation date is one baseline event
   (`id = "cp:<posting id>"`).
3. A settlement reduces its obligation's outstanding amount (`amount − SUM(settlement.delta)`).
   Only the outstanding part of an obligation becomes an expected event.
4. Overdue obligations follow the existing conservative rule (overdue outflow is immediate,
   overdue inflow is unscheduled).
5. An accepted order's cash flows enter future evaluations only as obligations the acceptance
   created (step N4), never again from the order itself (`ORDER_ALREADY_ACCEPTED` stays).

Optional second line of defence (R3): set `origin` / `source_id` / `order_id` on events so the
engine's duplicate checks run. Origins are the engine's `EventOrigin` values:
`actual_transaction` (postings), `expected_receipt` / `expected_payment` (open obligations by
direction), `order_commitment` (obligations created by accepting an order).

---

## 2. Work by category

### 2.1 Mandatory compatibility and safety (needed for any verdict)

| # | Work | Owner | Size |
|---|---|---|---|
| **M1** | Owner-stated records coverage (P-06): `mobile.business.records_complete_through` (nullable date; a change bumps `financial_revision`); a `records_coverage` block in cash settings; freeze it in the snapshot; five mapper lines (section 4.1). | Pantha + Tayeb (one date field) | about 1.5 days |
| **M1-tests** | Give the backend's test snapshot a coverage date. 15 backend tests fail without it; with it, all pass (verified with a simulated mapper). | Pantha | small |
| **M2** | Show a qualified verdict as qualified. Required only when the acknowledgement column (`records_gap_acknowledged_through`, phase B) ships: append the engine's condition message to `assumptions`, or use the summary (section 5.2). | Pantha | 0.5 day |

Must not be done to simplify M1: defaulting the date to today, to the latest posting or to a
far-future date; letting the AI confirm or acknowledge coverage (tested in
`tests/agent/test_coverage_boundaries.py` and `test_ask_v2.py`).

### 2.2 Required for the revised product (the Figma Make prototype)

| # | Work | Owner | Engine/AI support (ready) |
|---|---|---|---|
| **N1** | Explicit payment terms on the order: advance (amount or %), advance date, remaining date (or days after an anchor). Map to `order.payment_plan`. Removes the implicit advance discount and the hardcoded 7-day advance lead. | Pantha (contract, migration, mapper), Tayeb (draft form) | `PaymentPlan`, exact evaluation |
| **N2** | Typed order costs (production, supplier, other, ...) with **missing vs zero**: an unentered cost is `amount: null` (verdict withheld, `missing_inputs: ["cost:<id>"]`), a stated zero is `0`. | Pantha, Tayeb | `Cost.amount=None` |
| **N3** | Business policy as a business setting (`max_advance_bps`, optional `reserve_buffer_minor`) passed as `policy` (or to the helpers). Headline scenario `base`; stresses only when configured. | Pantha | `BusinessPolicy`, `owner.target_scenario` |
| **N4** | Accepting an order stores its exact schedule as obligations: the advance receivable on its date, the remaining receivable on its date, each known cost on its date (origin `order_commitment`). Today acceptance stores one gross receivable at order date + payment days and the supplier cost only. | Pantha | `cash_schedule` in `PlanFigures` gives every dated flow |
| **N5** | Return `summarize(...)` (`orderfit.summary.v1`) with every evaluation, so the app reads one conclusion. | Pantha (add a field), Tayeb (read it) | `engine.summarize` |
| **N6** | Live order fitting: a route calling `fit_order` (preview / minimum advance / bounded recommend). Replace the mock (`hooks.ts`, `orderFittingAvailable = isMock`). | Pantha (route), Tayeb (screen) | `engine.fit_order` |
| **N7** | Ask OrderFit v2 route calling `ask_orderfit`. | Pantha (route), Tayeb (chat sheet) | `agent.ask_orderfit` |

### 2.3 Optional or deferred

| Item | Decision |
|---|---|
| R3 event provenance (`origin`, `source_id`, `order_id`) | Optional; turns on duplicate checks. |
| `recommend` mode in the fitting screen | Optional; bounded search, run only on request. |
| Financing in Ask OrderFit | Deferred (approved). Ask refuses with `financing`; order fitting can preview hypothetical financing. |
| Installment schedules, production staging, work milestones, collecting unrelated receivables early | Not engine levers. Remove `stage_production`, `work_milestone` and `collect_receivable` from the fitting UI (they exist only in the old mock). |
| Chat persistence, vector store, RAG, more providers | Not needed. The app sends `pending` back for multi-turn clarification. |
| Engine reference ledger in production | Not used. |

---

## 3. Product audit: re-checked in the current code

None of these is resolved by passing tests. Each was checked in the code on 4 Dec 2026.

| Issue | Still present? | Evidence | Resolved by |
|---|---|---|---|
| Automatic advance discount | **Yes** | `services/evaluations.py:161` `deposit_discount_bps_per_10pct=50` | N1. Until then, `explicit_terms` evaluates the saved terms with no discount and says so (`LEGACY_ADVANCE_DISCOUNT_RULE_NOT_APPLIED`). The legacy grid still applies it in `analyse`. |
| Hardcoded advance dates | **Yes** | `evaluations.py:173` `deposit_lead_days=7`; grid `deposit_pcts=[0,10,20,25,30,40,50]` (`:172`) | N1 (store the agreed date). Helpers default to the saved advance date and report it (`ADVANCE_DATE_FROM_SAVED_TERMS` / `ADVANCE_DATE_ASSUMED`). |
| Accepted orders stored without exact schedules | **Yes** | `services/order_acceptance.py:134-145`: one receivable at order date + payment days, plus the supplier cost | N4 |
| Missing vs zero costs | **Yes** | `contracts/orders.py:53` `supplier_cost: SupplierCost \| None` (absent = no cost); `evaluations.py:88-97` maps only a present cost | N2 |
| Exact-plan evaluation not exposed | **Yes** (no route) | no caller of `evaluate_plan` outside the engine | N6, N7 |
| Order fitting unavailable live | **Yes** | mobile `hooks.ts` `orderFittingAvailable = isMock`; mock in `src/lib/mock/order-fitting.ts` | N6 |
| Missing policy mapping | **Yes** | `_to_engine_input` passes no `policy`; target fixed to `downside` (`:168`) | N3 |

The legacy grid can also disagree with the exact assessment. On OF-01 the legacy decision is
`accept_with_changes` with plan `dep40`, which only works in the base scenario while the target
is `downside`. On Nahar the grid recommends a 100% advance; the exact minimum is ৳68,000. The
summary flags these (`legacy.consistent = false`, `LEGACY_DECISION_DIFFERS`,
`LEGACY_RECOMMENDATION_DIFFERS`) so the app never shows two conclusions.

---

## 4. Mapping (backend)

### 4.1 M1: coverage (works with today's mapper)

```python
# services/evaluations.py, in _to_engine_input(snapshot_payload)
cov = snapshot_payload.get("baseline_coverage") or {}
engine_kwargs["baseline_coverage"] = BaselineCoverage(
    complete_through=cov.get("complete_through"),             # owner-stated, never defaulted
    gap_acknowledged_through=cov.get("gap_acknowledged_through"),  # phase B only
)
```

`engine.required_coverage(engine_input)` tells the app the exact date needed before the owner
confirms (boundary verified: OF-01 needs records through 2027-01-27; 2027-01-26 is withheld).

### 4.2 N1–N3: the revised order (pseudocode)

```python
order = {
    "revenue": o.order_value_minor,
    "anchor_dates": {"order": o.order_date, "delivery": o.delivery_date,
                     "invoice": o.invoice_date or o.delivery_date},
    "costs": [
        {"id": c.id, "kind": c.kind,            # production / supplier_payment / other / ...
         "date": c.date,
         "amount": c.amount_minor,              # None when the owner has not entered it
         "incremental": True, "deferrable": False}
        for c in o.costs
    ],
    "payment_plan": {
        "advance": ({"amount_minor": o.advance_minor} if o.advance_minor is not None
                    else {"bps": o.advance_bps}) | {"date": o.advance_date},
        "remaining": ({"date": o.remaining_date} if o.remaining_date
                      else {"anchor": o.remaining_anchor, "days": o.remaining_days}),
    },
    # No "terms" and no deposit_discount_bps_per_10pct (no implicit discount).
}
engine_kwargs["policy"] = {"max_advance_bps": business.max_advance_bps,
                           "reserve_buffer_minor": business.reserve_buffer_minor}
engine_kwargs["owner"]["target_scenario"] = "base"
engine_kwargs["scenarios"] = configured_stresses or {"downside": {}, "severe": {}}
```

`docs/appquest/integration/fixtures/revised/*.input.json` are complete, valid examples.

### 4.3 N4: accepting an order (pseudocode)

```python
ev = evaluate_plan(engine_input)                  # the exact saved plan
for flow in summarize(ev).current_plan.cash_schedule:
    if flow["amount_minor"] > 0:                  # received/paid parts are already postings
        create_obligation(direction=flow["direction"], amount_minor=flow["amount_minor"],
                          event_date=flow["date"], source="order_acceptance",
                          accepted_order_id=order.id)   # origin order_commitment (R3)
```

Use the stored figures from the evaluation the owner accepted (same `input_hash`), not a fresh
calculation.

---

## 5. Engine and AI helpers

All are pure functions: no database, no network. Import from `orderfit_mobile.engine` and
`orderfit_mobile.agent`. Money is integer **minor units**; dates are ISO dates.

### 5.1 `required_coverage(engine_input, adjustments=None) -> CoverageRequirement`

The records date this order (or plan) needs: `status`, `required_through`, `required_by`,
`covered_through`, `acknowledged_through`, `gap_days`, `blocking`. Same method as the engine
(it runs the evaluation). Never invents or acknowledges coverage.

### 5.2 `summarize(result) -> FinancialSummary` (`orderfit.summary.v1`)

From `analyse(...)` (an order evaluation) or `evaluate_plan(...)` (one exact plan). Fields the
app needs:

| Field | Meaning |
|---|---|
| `status` | order: `safe` / `adjust` / `review` / `unsafe`; plan: `safe` / `not_safe` / `review` |
| `status_reason` | e.g. `plan_safe`, `financially_unsafe`, `policy_prohibited`, `missing_input`, `coverage_withheld` |
| `verdict` | `final` / `qualified` / `withheld` / `none`. Withheld or none: show figures, **no verdict** |
| `conditions` | why a verdict is qualified, e.g. `COVERAGE_GAP_ACKNOWLEDGED`, `SUPPLIER_AGREEMENT_NOT_CONFIRMED` |
| `coverage` | the P-06 view (required / covered / gap days) |
| `missing_inputs` | e.g. `["cost:other"]` |
| `current_plan`, `recommended_plan` | `PlanFigures`: headline scenario figures (lowest cash and date, above/below reserve, extra cash needed), terms, profit, policy violations, eligibility, dated cash schedule |
| `minimum_advance` | exact minimum within policy and financially |
| `eligible_to_apply`, `eligibility_reasons` | whether terms may be applied |
| `legacy` | the old decision fields and whether they agree |

### 5.3 `explicit_terms(engine_input) -> ExplicitTerms`

Converts legacy `order.terms` to an explicit `payment_plan` with the **saved advance (0)** and
no discount rules, with a notice. Lets exact plans run on today's mapper output.

### 5.4 `fit_order(engine_input, FitRequest, policy=None) -> FitResponse` (`orderfit.fit.v1`)

| `mode` | Request | Result |
|---|---|---|
| `preview` | `advance` (amount or bps, optional date), `remaining`, `cost_dates`, `supplier_charges`, `supplier_extension`, `supplier_agreed`, `hypothetical_financing` | the exact plan, `result_role = preview` |
| `minimum_advance` | optional `advance_date` plus any other adjustment | smallest advance that works, re-evaluated exactly (`minimum_within_policy` or `minimum_outside_policy`) |
| `recommend` | `alternatives` only | the bounded `recommend_plans` search; run on request only |

Every response includes `saved` (the saved terms, exactly), `result`, `comparisons` per
scenario (lowest cash, change, above reserve, days below, extra cash, profit), and `notices`
(assumed dates, legacy discount not applied). `include_series` adds the daily chart data.

Fitting levers and the old mock:

| Prototype / mock action | Engine lever |
|---|---|
| Ask for an advance (amount or %) | `advance` |
| Move the advance earlier | `advance.date` |
| Remaining payment date | `remaining` |
| Pay a supplier later / earlier | `cost_dates` (+ `supplier_agreed` once agreed) |
| Supplier charge for later payment | `supplier_charges` or `supplier_extension` |
| Hypothetical financing | `hypothetical_financing` (never assumed available) |
| `stage_production`, `work_milestone`, `collect_receivable` | **not supported**: remove |

### 5.5 `ask_orderfit(AskRequest, OrderContext) -> AskResponse` (`agent.ask.v2`)

The backend builds `OrderContext` from its own records after authorization:
`business_id`, `order_id`, `order_ref`, `customer_name`, `input_version`,
`financial_revision`, `engine_input` (the mapped input, with coverage) and `policy`.
Build `engine_input` with the same `_to_engine_input` used for evaluations (the agent never
imports the services: `tests/agent/test_agent_boundaries.py`).

Request (from the app):

```json
{"question": "সরবরাহকারী যদি ৫% বেশি নেয়?",
 "context": {"order_id": "…", "input_version": 3, "financial_revision": 2,
             "saved_input_hash": "…"},
 "pending": null,
 "reply_language": "auto"}
```

Response `status`:
- `completed`: `changes` (as read, with text), `original` and `hypothetical` summaries,
  `comparisons`, `answer` sentences, `warnings` (policy, coverage, missing input),
  `notices` (assumptions such as the advance date), `short_summary` (ASCII ≤160);
- `needs_clarification`: `clarification`, `options` (chips) and `pending`. Send `pending`
  back unchanged with the next message;
- `unsupported`: `unsupported_reason` (`cross_order`, `action_request`,
  `coverage_statement`, `financing`, `installments`, `production_timing`) and a message;
- `rejected`: `error.code`, e.g. `STALE_CONTEXT`, `STALE_CLARIFICATION`, `WRONG_ORDER`,
  `UNGROUNDED_VALUE`, `OUT_OF_RANGE`, `DATE_IN_PAST`, `NOT_APPLICABLE`, `SUSPICIOUS_INPUT`,
  `TOO_MANY_CLARIFICATIONS`.

Always: `advisory` ("Advisory only. Your original order hasn't changed. Nothing has been sent to
your customer."), `provenance` (`template` / `live` / `recorded` / `mock`,
`model_consulted`, `fallback_code`), `language`, `changed_saved_input: false`.

Behaviour: the deterministic grammar reads English, Bangla and Banglish (Bangla numerals
normalized) and decides every refusal. A model (existing `llm.py` provider, mode `live` or
`recorded`) is consulted only when the grammar cannot read a question; its proposal is
validated the same way. Every value must be written in the question.

---

## 6. Routes (proposal for Pantha; names and paths are yours)

| Route | Calls | Notes |
|---|---|---|
| `GET /orders/{id}/evaluation` (existing) | add `summary: summarize(result)` | additive field |
| `GET /business/coverage-requirement?order_id=` | `required_coverage` | for the "confirm records through" prompt |
| `POST /orders/{id}/fit` | `fit_order(engine_input, FitRequest, policy)` | 400 on `PlanInputError` (`code`, `message`) |
| `POST /orders/{id}/ask` | `ask_orderfit(AskRequest, OrderContext)` | the response is the body |

For each: authenticate, load the order **of the caller's business** (tenant check), build the
input from the current confirmed snapshot with the same mapper as evaluations, reject stale
versions (`input_version`, `financial_revision`), and never write anything. Ask and fit are
read-only; nothing they return may be applied without the existing human approval flow.

---

## 7. Mobile (Tayeb)

- Read `summary.status` and `summary.verdict` for the headline. With `verdict` `withheld` or
  `none`, show figures but no Safe / Unsafe word, plus the reason (`missing_inputs` or
  `coverage`).
- Show `conditions` when `qualified`.
- Show `legacy` fields only if `legacy.consistent`; otherwise show the summary.
- Order fitting: replace the mock with `POST /orders/{id}/fit`; drop unsupported actions.
- Ask OrderFit: send `pending` back; render `options` as chips; render `answer`, `warnings`,
  `notices` and `advisory`. Do not compute or reformat figures; they come formatted in the
  reply language (lakh grouping, Bangla numerals for Bangla).
- Do not display or edit coverage from the chat; the cash settings screen is the only place.

---

## 8. Reference fixtures

`docs/appquest/integration/fixtures/` (see its README):
- `legacy/of01_engine_input.json`: what today's mapper produces (drift-guarded by
  `tests/agent/test_ask_v2.py::test_the_mapper_still_produces_the_legacy_fixture`);
- `legacy/of01_coverage_states.json`: the five coverage states and their summaries;
- `revised/OF-2841/2839/2836/2832.*.json`: the prototype's four orders (safe, adjust, review,
  unsafe) with summaries;
- `revised/fit_examples.json`: fitting requests and responses.

All are recomputed by `backend/tests/engine/test_integration_fixtures.py`, with key figures
checked by hand. Ask OrderFit examples on Nahar are in `backend/tests/agent/test_ask_v2.py`.

---

## 9. Acceptance per step

| Step | Done when |
|---|---|
| M1 | An evaluation with `complete_through` covering `required_through` returns a final verdict; one day short is withheld with the engine's message; backend tests updated and green. |
| N1–N3 | `revised/*.input.json` shapes come out of the mapper; no `deposit_discount_bps_per_10pct`; `policy` present; target `base`. |
| N4 | After acceptance, a new evaluation's baseline contains the order's schedule exactly once (no gross receivable at a fixed lag). |
| N5 | The app's headline uses `summary.status` / `verdict` only. |
| N6 | Fitting screen live; the fixture requests give the fixture responses. |
| N7 | Both prototype questions in English, Bangla and Banglish answer with the test figures; stale and cross-order questions are rejected. |

---

## 10. Test status (4 Dec 2026, local, branch `dev/financial-ai`, uncommitted work)

| Check | Result | Kind |
|---|---|---|
| `ruff check .` (backend) | pass | real |
| Full backend `pytest -q` (no Docker) | **763 passed, 3 failed, 59 skipped** | real |
| — the 3 failures | `tests/test_engine_compute.py`: OF-01 reference, tight-cash counter terms, fixed supplier before deposit. All raise `EvaluationNonVerdictError`: "Cash records are not confirmed as complete … through 2027-01-27". This is P-06 working on today's mapper; fixed by M1 + M1-tests. | real, **unresolved backend integration** |
| — the 59 skips | PostgreSQL suites (`test_mobile_postgres.py`, `test_pro_activation.py`, `test_pro_sms.py`, …) need `ORDERFIT_MOBILE_TEST_DOCKER=1`. **Not run here**; earlier assessment reported more coverage-related failures among them. | not run |
| Agent tests (`tests/agent`) | 220 passed | mixed: `test_whatif_engine.py` (v1) uses the **simulated** coverage fixture `records_confirmed` (stands in for M1); `test_coverage_boundaries.py` runs **without** it and pins the withheld behaviour; v2 tests use engine inputs that carry coverage (the revised fixtures) |
| Engine tests and integration fixtures (`tests/engine`) | pass (part of the 763) | real (engine inputs carry their own coverage) |
| Legacy equivalence (`check_legacy_equivalence.py`) | 26 of 26 identical apart from the calculator version, null `dishonours`/`cancellations`, the P-06 gate (`needs_input` without coverage) and the 0.6.0+ assessment | real |

No result above uses a running API, database, deployed provider or the mobile app.
