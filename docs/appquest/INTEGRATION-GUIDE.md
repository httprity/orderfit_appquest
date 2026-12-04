# OrderFit integration guide (engine 0.8.0, Ask OrderFit v2)

**Audience:** Pantha (backend), Tayeb (mobile), Sazid (deployment).
**Owner:** Samprity (Financial Engine & AI).

**Status: integration handover, not a production release.**
- The Financial Engine (`engine-0.8.0`) and Ask OrderFit v2 (`agent.ask.v2`) are finished
  deliverables within the engine/AI scope.
- They are committed on `dev/financial-ai`, with handover branch `release/financial-ai`, in
  `github.com/httprity/orderfit_appquest` (commit `6f519c3` and later documentation commits).
- They are **not yet integrated**. No API route, migration, mobile screen or deployment uses
  the new helpers. Every real evaluation stays withheld until the mandatory P-06 step (M1) is
  done; that withholding is deliberate and must not be bypassed.

This is the one document to integrate from. It replaces day-to-day use of the version-specific
handoffs (`P-06-COVERAGE-HANDOFF.md`, `ENGINE-0.6.0/0.7.0/0.8.0-HANDOFF.md`,
`INTEGRATION-IMPACT-v0.4-v0.8.md`), which remain the record of why each rule exists.
Everything new is **additive**.

Contents:
1. Ownership and boundary
2. Work by category
3. Product audit
4. Pantha: implementation checklist
5. Tayeb: screen-by-screen integration
6. Engine and AI helper reference
7. Routes: existing and proposed
8. Fixtures
9. Acceptance
10. Test status
11. Open items for the product owner

---

## 1. Ownership and the integration boundary

| Concern | Owner | Source of truth |
|---|---|---|
| Cash postings, obligations, settlements, opening balance, revisions, order lifecycle, acceptance | Backend (Pantha) | `mobile.*` tables and `services/` |
| Which records go into an evaluation (the confirmed snapshot) | Backend | `_resolve_review` → confirmed snapshot |
| Mapping a snapshot to `EngineInput` | Backend | `services/evaluations._to_engine_input` |
| Every financial figure, verdict, coverage rule, plan evaluation, minimum advance, forecast | Engine | `orderfit_mobile/engine` (pure, no I/O) |
| Reading a question, validating its values, rendering answers | AI | `orderfit_mobile/agent` |
| Screens | Mobile (Tayeb) | renders engine/AI responses; computes nothing |

**One production ledger: Pantha's.** The engine's `engine/ledger.py` is a reference model. The
engine computes from an input built per request from Pantha's rows. It never stores, settles
or allocates anything.

### Exactly-once rule for actuals and settlements (existing behaviour, keep it)

1. A posting dated **before** the evaluation date is in the opening balance, never also a
   baseline event.
2. A posting dated **on or after** the evaluation date is one baseline event
   (`id = "cp:<posting id>"`).
3. A settlement reduces its obligation's outstanding amount (`amount − SUM(settlement.delta)`);
   only the outstanding part becomes an expected event.
4. Overdue obligations follow `services/obligation_forecast.obligation_forecast`: an overdue
   outflow is immediate, an overdue inflow is unscheduled.
5. An accepted order's flows enter later evaluations only as the obligations its acceptance
   created, never again from the order (`ORDER_ALREADY_ACCEPTED` stays).

Optional second line of defence (R3): set `origin` / `source_id` / `order_id` on events.
`origin` takes the engine's `EventOrigin` values:
- `actual_transaction` for postings;
- `expected_receipt` / `expected_payment` for open obligations;
- `order_commitment` for obligations created by accepting an order.

---

## 2. Work by category

### 2.1 Mandatory compatibility and safety (no verdict without it)

| # | Work | Owner |
|---|---|---|
| **M1** | Owner-stated records coverage (P-06): store a "records complete through" date on the business (a change bumps `financial_revision`), expose it in cash settings, freeze it in the confirmed snapshot, pass it as `baseline_coverage` (section 4, step 1). | Pantha, Tayeb (one field) |
| **M1-tests** | Give backend test snapshots a coverage date: clears the 3 failing `tests/test_engine_compute.py` tests and the Docker-suite equivalents. | Pantha |
| **M2** | Show a qualified verdict as qualified. Required only if gap acknowledgement (phase B) ships. | Pantha, Tayeb |

Never: default the coverage date (today, latest posting, far future); let the AI confirm or
acknowledge coverage.

### 2.2 Required for the revised product (Figma Make prototype)

| # | Work | Owner |
|---|---|---|
| **N1** | Explicit payment terms on the order: advance (amount or %), advance date, remaining date (or days after an anchor). Removes the implicit advance discount and the fixed 7-day advance lead. | Pantha, Tayeb |
| **N2** | Typed order costs with **missing vs zero** (`amount: null` = not entered → verdict withheld). | Pantha, Tayeb |
| **N3** | Business policy as a business setting (`max_advance_bps`, optional `reserve_buffer_minor`) passed as `policy`. Keep the approved scenario rule: **target Downside by default**, Normal, Downside and Severe returned separately (section 4, step 4). | Pantha, Tayeb (settings) |
| **N4** | Accepting an order stores its exact cash schedule as obligations (section 4, step 6). | Pantha |
| **N5** | Return `summarize(...)` with every evaluation. | Pantha, Tayeb |
| **N6** | Live order fitting (`fit_order`) replacing the mock. | Pantha, Tayeb |
| **N7** | Ask OrderFit v2 route (`ask_orderfit`) and chat sheet. | Pantha, Tayeb |
| **N8** | Home and Cash forecast from `forecast_baseline` (section 4, step 9). | Pantha, Tayeb |

### 2.3 Optional or deferred

| Item | Decision |
|---|---|
| R3 event provenance | Optional; turns on duplicate checks. |
| `recommend` mode in fitting | Optional; bounded search, on request only. |
| Financing in Ask OrderFit | Deferred; Ask refuses. Fitting can preview hypothetical financing. |
| Installments, production staging, work milestones, early collection of unrelated receivables | Not engine levers; remove from the fitting UI. |
| Chat persistence, vector store, RAG, more AI providers | Not needed. |

---

## 3. Product audit: re-checked in the current code (4 Dec 2026)

None of these is resolved merely because tests pass.

| Issue | Still present? | Evidence | Resolved by |
|---|---|---|---|
| Automatic advance discount | **Yes** | `services/evaluations.py:161` `deposit_discount_bps_per_10pct=50` | N1 (until then `explicit_terms` evaluates saved terms without it and says so) |
| Hardcoded advance dates | **Yes** | `evaluations.py:173` `deposit_lead_days=7`; grid `[0,10,20,25,30,40,50]` | N1 |
| Accepted orders stored without exact schedules | **Yes** | `services/order_acceptance.py`: one receivable at order date + payment days, plus the supplier cost | N4 |
| Missing vs zero costs | **Yes** | `contracts/orders.py:53` `supplier_cost: SupplierCost \| None` | N2 |
| Exact-plan evaluation not exposed | **Yes** | no route calls `evaluate_plan` | N6, N7 |
| Order fitting unavailable live | **Yes** | mobile `hooks.ts` `orderFittingAvailable = isMock` | N6 |
| Missing policy mapping | **Yes** | `_to_engine_input` passes no `policy`; the mobile advance-policy save works only in mock mode (`useSaveAdvancePolicy`) | N3 |

The mapper's `target_scenario="downside"` (`evaluations.py:168`) is the approved default and
stays.

The legacy grid can disagree with the exact assessment: OF-01 legacy `accept_with_changes` /
`dep40` is feasible only in the Normal scenario; Nahar's grid recommends a 100% advance where
the exact minimum is ৳68,000. The summary flags this (`legacy.consistent = false`).

---

## 4. Pantha: implementation checklist (in order)

Import from `orderfit_mobile.engine`:
`analyse`, `evaluate_plan`, `summarize`, `required_coverage`, `explicit_terms`, `fit_order`,
`FitRequest`, `forecast_baseline`, `ForecastInput`; and from `orderfit_mobile.engine.models`:
`BaselineCoverage`, `BusinessPolicy`.

Import from `orderfit_mobile.agent`: `ask_orderfit`, `AskRequest`, `OrderContext`,
`AgentSettings`.

Each step lists what to do, the mapping, and when it is done.

**Existing behaviour that must stay unchanged:**
- authentication;
- business scope (`set_scope`) and roles;
- the exactly-once rules (section 1);
- the business-lock-then-order-lock ordering;
- idempotency keys;
- `financial_revision` / `input_version` freshness;
- `snapshot_forecast_is_current`;
- `ORDER_ALREADY_ACCEPTED`;
- evaluation operations (202 + resume);
- settlements, cheques, cancellations;
- the v1 what-if route;
- audit log;
- AppLink.

### Step 1: M1 coverage (mandatory)

1. **Migration.** Add `mobile.business.records_complete_through date NULL`. Bump
   `financial_revision` on change, like opening cash.
   - Phase B only: `records_gap_acknowledged_through date NULL`.
2. **Settings contract.** Add a `records_coverage: {complete_through, gap_acknowledged_through}`
   block to `CashSettingsInput` / `CashSettingsView` (existing `PATCH/GET .../cash-settings`).
3. **Snapshot.** In `_resolve_review`, add `baseline_coverage` to the snapshot candidate, so it
   is hashed and frozen.
4. **Mapper** (`_to_engine_input`):
   ```python
   cov = snapshot_payload.get("baseline_coverage") or {}
   baseline_coverage = BaselineCoverage(
       complete_through=cov.get("complete_through"),              # never defaulted
       gap_acknowledged_through=cov.get("gap_acknowledged_through"))
   ```
5. **Tests.** Add a coverage date to the snapshots in `tests/test_engine_compute.py` and the
   Docker suites.

Reference: `fixtures/legacy/of01_coverage_states.json`.

Done when:
- coverage through 2027-01-27 gives a final verdict on OF-01;
- 2027-01-26 is withheld with the engine's message;
- `pytest -q` and the Docker suites pass.

### Step 2: N5 summary on evaluations

In `compute_order_evaluation`, store `summarize(result).model_dump(mode="json")` with the
evaluation result. Return it as an additive `summary` field on the existing
`GET .../evaluations/{evaluation_id}`.

Reference: `fixtures/revised/*.summary.json`.

Done when: the field equals the fixture for the fixture inputs.

### Step 3: N1–N2 explicit terms and typed costs

1. **Order contract and draft** (`CreateOrder`, `PATCH .../orders/{id}`). Add:
   - `advance_minor` or `advance_bps`, plus `advance_date`;
   - `remaining_date` (or `remaining_anchor` + `remaining_days`);
   - `costs: [{id, kind, date, amount_minor | null}]`, where null means not entered and 0 means
     none.
2. **Mapper:**
   ```python
   order = Order(
       revenue=o.order_value_minor,
       anchor_dates={"order": o.order_date, "delivery": o.delivery_date,
                     "invoice": o.invoice_date or o.delivery_date},
       costs=[Cost(id=c.id, kind=c.kind, date=c.date, amount=c.amount_minor,
                   # stock already owned: no new cash and no order cost
                   incremental=c.kind != "existing_inventory",
                   deferrable=False) for c in o.costs],
       payment_plan={
           "advance": ({"amount_minor": o.advance_minor} if o.advance_minor is not None
                       else {"bps": o.advance_bps}) | {"date": o.advance_date},
           "remaining": ({"date": o.remaining_date} if o.remaining_date
                         else {"anchor": o.remaining_anchor, "days": o.remaining_days})},
       # no terms=..., no deposit_discount_bps_per_10pct
   )
   ```
3. **Confirm-review findings.** A missing cost is a non-blocking finding. It must never be
   auto-acknowledged as zero.

Done when:
- the mapper output has no `deposit_discount_bps_per_10pct`;
- a missing cost gives `verdict: withheld`, `missing_inputs: ["cost:<id>"]`.

### Step 4: N3 policy and scenarios

```python
policy = BusinessPolicy(max_advance_bps=business.max_advance_bps,          # None = no limit
                        reserve_buffer_minor=business.reserve_buffer_minor)
owner.target_scenario = business.target_scenario or "downside"              # approved default
scenarios = business.stresses or {                                          # today's values
    "downside": Stress(order_receipt_delay_days=15, ar_delay_days=5, cost_overrun_bps=0),
    "severe": Stress(order_receipt_delay_days=45, ar_delay_days=15, cost_overrun_bps=300)}
```

- Normal (`base`) is always calculated.
- Downside and Severe are returned separately, in `scenarios` of every `PlanFigures` and
  `comparisons`.
- `headline` is the target scenario.
- Persist the policy behind the existing advance-policy UI (live save is mock-only today).

Done when: `policy` reaches the engine and a 40% advance on Nahar reports `MAX_ADVANCE`.

### Step 5: N6 order fitting route (proposed)

`POST .../orders/{order_id}/fit` with a `FitRequest` body. It:
1. loads the confirmed snapshot of a confirmed order;
2. checks `expected_input_version` / `expected_financial_revision` like the v1 what-if route
   (`services/whatifs._validate_current_snapshot`);
3. maps with `_to_engine_input`;
4. returns `fit_order(engine_input, request, policy)`.

Read-only. A `PlanInputError` becomes a 422 with `{code, message}`.

Reference: `fixtures/revised/fit_examples.json`.

Done when: each fixture request returns its fixture response.

### Step 6: N4 order acceptance with an exact schedule

Extends the existing `accept_order`. Do not change its lock order or idempotency:

```python
# One transaction (existing):
lock business FOR UPDATE                     # existing: revision = financial_revision
idempotency check on (actor, command_key)    # existing
lock order FOR UPDATE                         # existing; reject accepted / not confirmed
evaluation = live evaluation == body.evaluation_id
    and evaluation.snapshot_id == order.confirmed_snapshot_id
    and evaluation.financial_revision == revision      # freshness, else 409 STALE_EVALUATION
    and snapshot_forecast_is_current(snapshot)
summary = evaluation.stored_summary                    # stored in step 2, never recomputed
require summary.verdict in ("final", "qualified")
    and summary.current_plan.eligible_to_accept        # else 409 ORDER_TERMS_INELIGIBLE
insert order_acceptance(accepted_by=actor, ...)        # the human approval record
for flow in summary.current_plan.cash_schedule:        # advance, remaining, each known cost
    if flow.amount_minor > 0:                          # parts already paid are postings
        insert obligation(direction=flow.direction, amount_minor=flow.amount_minor,
                          event_date=flow.date, source="order_acceptance",
                          accepted_order_id=order.id)  # R3: origin order_commitment
# The existing obligation trigger bumps financial_revision, making other evaluations stale.
insert audit_log(...)
```

Rules:
- **Accept only what the owner saw.** Accept the saved terms of a fresh evaluation.
- **Fit and Ask results are never applied directly.** To adopt them, the owner edits the order
  (`PATCH`). That raises `input_version`; the owner then re-confirms and re-evaluates, and only
  then can accept.
- **No unpaid flows, no obligations.** A flow with no unpaid amount creates no obligation.

Done when:
- after acceptance, a new evaluation's baseline holds each scheduled flow exactly once;
- older evaluations are stale.

### Step 7: N7 Ask OrderFit v2 route (proposed)

`POST .../orders/{order_id}/ask` with an `AskRequest` body.

1. **Scope and load.** Use the same scope and load as the v1 what-if route.
2. **Build the context:**
   ```python
   ctx = OrderContext(business_id=b, order_id=str(order_id), order_ref=order.public_ref,
                      customer_name=customer.name, input_version=order.input_version,
                      financial_revision=revision,
                      engine_input=_to_engine_input(snapshot_payload),  # with coverage (M1)
                      policy=policy)
   return ask_orderfit(body, ctx, settings=AgentSettings())
   ```
3. **Stale requests.** Stale and wrong-order requests come back as `status: rejected` in the
   body. Return 200 with the body; the app shows the message.

Live AI: the route passes only `settings`. With `ORDERFIT_MOBILE_AI_MODE=live` plus
`..._API_KEY`, `..._BASE_URL` and `..._MODEL`, `agent/llm.py` builds the existing
OpenAI-compatible provider itself, exactly as for v1 (`services/whatifs.preview_order_what_if`).
- Do not pass `provider=`: that argument is for tests and the developer CLI.
- With mode `template` (the default) no key is needed and no model is called.
- The key stays server-side.

Reference: `backend/tests/agent/test_ask_v2.py`.

Done when: both prototype questions work in English, Bangla and Banglish on a seeded order,
and a stale `input_version` is rejected.

### Step 8: coverage requirement for the prompt (proposed)

`GET .../orders/{order_id}/coverage-requirement` returns `required_coverage(engine_input)`.
The app uses it to say "Confirm records through <date>".

### Step 9: N8 Home and Cash forecast (proposed)

`forecast_baseline(ForecastInput) -> BaselineForecast` is the business cash forecast without an
order. It uses the same simulation as an order evaluation, so its baseline figures match day by
day.

1. **Build `ForecastInput.ledger`** (`BusinessLedger`) per request from Pantha's rows,
   read-only:
   - `as_of`, `currency`;
   - `opening` (balance and date);
   - `transactions` = postings;
   - `obligations`, `settlements`;
   - `orders` = accepted orders;
   - `baseline_coverage` = the M1 date.

   This is a computation input, not a stored ledger.
2. **Other fields:** `reserve_minor`, `days` (≤366), `policy`, optional `scenarios` (the same
   stresses as step 4).
3. **Output:**
   - headline: `cash_on_hand_minor`, `available_above_reserve_minor`, `lowest_cash_minor` /
     `lowest_cash_date`, `days_below_reserve`, `first_reserve_breach`;
   - `scenarios[]` with `days[]` (chart);
   - a P-06 claim (`claim_status`): without confirmed coverage, "no breach" is reported as
     `no_breach_in_recorded_data`, never as healthy;
   - `status: blocked_data_conflict` when records conflict.
4. **Route:** `GET .../cash-forecast?days=30`.

Reference: `backend/tests/engine/test_forecast.py`.

---

## 5. Tayeb: screen-by-screen integration

**Rules for every screen:**
- **Primary reference:** the revised Figma Make prototype.
- **No new screens:** the four order states are variants of the existing order screen
  (`deals/[id]`).
- **No frontend calculations:** display engine/AI fields as given.
- **Money:** minor units; format with the existing money formatter. Ask OrderFit answers come
  pre-formatted.
- **Logout or business change:** clear cached financial results.

**Shared states:**

| State | Behaviour |
|---|---|
| Loading | existing `QueryBoundary`; evaluations are operations (202, poll/resume, existing hooks) |
| Error | show the API `message`; keep the last confirmed figures only if labelled as earlier |
| Missing data | `summary.missing_inputs` non-empty: show figures, no verdict word, "Enter <cost>" link |
| Coverage withheld | `summary.verdict == "withheld"` with `coverage.blocking`: "Confirm your cash records through <coverage.required_through>" → Settings |
| Stale | API `409 STALE_EVALUATION` / `STALE_*` or Ask `rejected/STALE_CONTEXT`: "This order changed; reload" and re-fetch |
| Qualified | `verdict == "qualified"`: show each `conditions` message |
| Policy | `current_plan.policy_violations` / `status_reason == "policy_prohibited"`: "Outside your business policy", accept disabled |

**Legend for the screen tables:**
- **Exists** = route in production code today.
- **Proposed** = section 7, to be added by Pantha.

### Home (`(tabs)/index.tsx`)

| | |
|---|---|
| Preserve | layout, order shortcuts, order register, role checks |
| API | **Proposed** `GET .../cash-forecast?days=30`; **exists** `GET .../orders` |
| Display | `cash_on_hand_minor`, `available_above_reserve_minor`, `lowest_cash_minor` on `lowest_cash_date`, `days_below_reserve`, `first_reserve_breach` |
| States | forecast `claim_status` withheld → "Based on recorded data; confirm records to rely on it"; `blocked_data_conflict` → "Records conflict, check Cash" |
| Today | live mode has no overview data (`useOverview` is mock-only) |
| Accept | forecast acceptance test in `test_forecast.py` |

### Orders (`(tabs)/orders.tsx`)

| | |
|---|---|
| Preserve | list, filters, status pills |
| API | **exists** `GET .../orders` |
| Display | pill from the latest evaluation's `summary.status` (Safe / Adjust / Review / Unsafe); none while not evaluated |
| Disable | nothing new |

### New Order (`deals/new.tsx`)

| | |
|---|---|
| Preserve | buyer selection, progress steps, idempotent create |
| API | **exists** `POST .../orders`, `PATCH .../orders/{id}` (fields extended by N1/N2) |
| Request | value, dates, advance (amount or %) and `advance_date`, `remaining_date`, `costs[]` with "Not known yet" (null) distinct from 0 |
| Then | **exists** `GET .../orders/{id}/review` → `POST .../confirm` → `POST .../orders/{id}/evaluations` (202) → `GET .../evaluations/{id}` |
| Validation | form checks only (dates order, non-negative); no financial maths |
| Fixtures | `fixtures/revised/*.input.json` show the four seeded orders' terms |

### Order result: Safe (`deals/[id]`, `summary.status == "safe"`)

| | |
|---|---|
| Display | `current_plan.headline`: `lowest_cash_minor` / `lowest_cash_date`, `above_reserve_minor`; scenarios Normal / Downside / Severe from `current_plan.scenarios`; profit `net_profit_minor` |
| Buttons | Accept → **exists** `POST .../orders/{id}/accept {evaluation_id}`, enabled only if `verdict` is final/qualified and `current_plan.eligible_to_accept`; Ask OrderFit; Fit order |
| Fixture | `revised/OF-2841.summary.json` (lowest ৳7,30,000 on 18 Dec, ৳80,000 above reserve) |

### Order result: Adjustable (`summary.status == "adjust"`)

| | |
|---|---|
| Display | saved terms' shortfall (`current_plan.headline.above_reserve_minor` negative); the recommendation `recommended_plan` (e.g. exact minimum advance and date); `minimum_advance.within_policy_minor` / `within_policy_display_bps` |
| Buttons | "Use these terms" opens the order edit prefilled from `recommended_plan`; the owner saves → re-confirm → re-evaluate. Accept disabled for the saved terms (not eligible). Fit order → **proposed** `POST .../fit` |
| Fixture | `revised/OF-2839.summary.json` (minimum advance ৳68,000 on 18 Dec); `fit_examples.json` (10% upfront → ৳4,500 above reserve) |
| Legacy | ignore `legacy.recommended_plan_id` unless `legacy.consistent` |

### Order result: Review (`summary.status == "review"`)

| | |
|---|---|
| Display | figures from `current_plan` labelled "not a verdict"; the reason: `missing_inputs` ("Other costs not entered") or `coverage` |
| Buttons | "Enter costs" → order edit; "Confirm records" → Settings. Accept disabled |
| Fixture | `revised/OF-2836.summary.json`; `legacy/of01_coverage_states.json` |

### Order result: Unsafe (`summary.status == "unsafe"`)

| | |
|---|---|
| Display | shortfall, `extra_cash_needed_minor`, `first_shortfall_date`; `minimum_advance.status` (`proven_infeasible` → "No advance on <advance_date> can make this work"); a policy-blocked option as "outside policy" |
| Buttons | Accept disabled; Fit order (try an earlier advance date, supplier date); Ask OrderFit |
| Fixture | `revised/OF-2832.summary.json`; `fit_examples.json` Apon cases |

### Order fitting panel (inside the order screen)

| | |
|---|---|
| API | **proposed** `POST .../orders/{id}/fit` with `FitRequest` (`mode` preview / minimum_advance / recommend) |
| Response | `saved`, `result` (summaries), `comparisons[]` (per scenario: lowest cash, change, above reserve, profit change), `minimum_advance`, `notices` |
| Remove | mock actions `stage_production`, `work_milestone`, `collect_receivable` |
| Rule | a preview never changes the order; "Use" goes through order edit |

### Cash (`(tabs)/cash.tsx`)

| | |
|---|---|
| Preserve | entries, settlements, cheques, cancellations, corrections, unallocated cash (all **exist**) |
| API | **proposed** `GET .../cash-forecast` for the chart and lowest point |
| Display | `scenarios[].days[]` chart, reserve line, `first_reserve_breach` |
| States | after any posting/settlement, refetch (revision changed) |

### Settings (`more/settings.tsx`)

| | |
|---|---|
| Preserve | cash settings editor, reserve, roles |
| API | **exists** `GET/PATCH .../cash-settings` (extended by M1 with `records_coverage`); policy persistence is **proposed** (N3) |
| Fields | "My cash records are complete through" (date, never prefilled); advance limit (%) |
| Help | show `required_through` from **proposed** `GET .../orders/{id}/coverage-requirement` when coming from an order |

### Ask OrderFit (sheet on the order screen)

| | |
|---|---|
| Today | v1 **exists**: `POST .../orders/{id}/whatifs` (`useOrderWhatIf`) |
| v2 API | **proposed** `POST .../orders/{id}/ask` |
| Request | `question`, `context {order_id, input_version, financial_revision, saved_input_hash}`, `pending` (echo the last response's `pending`), `reply_language` |
| Display | `answer[]`, `changes[].text`, `warnings[]`, `notices[]`, `advisory`; optional comparison from `comparisons` |
| States | `needs_clarification` → show `clarification` and `options` as chips; `unsupported` → show `answer[0]`; `rejected` → show `error.message` (stale: reload) |
| Rules | no Apply / Send button; never edit coverage from chat; provenance badge from `provenance.interpretation` |
| Tests | `test_ask_v2.py` (10% upfront → ৳4,500 above reserve; supplier +5% → ৳5,77,000 on 21 Dec, ৳73,000 below) |

---

## 6. Engine and AI helper reference

Pure functions; integer minor units; ISO dates.

### `required_coverage(engine_input, adjustments=None) -> CoverageRequirement`

Fields: `status`, `required_through`, `required_by`, `covered_through`,
`acknowledged_through`, `gap_days`, `blocking`. It never invents or acknowledges coverage.

### `summarize(result) -> FinancialSummary` (`orderfit.summary.v1`)

| Field | Meaning |
|---|---|
| `status` | order: `safe` / `adjust` / `review` / `unsafe`; plan: `safe` / `not_safe` / `review` |
| `status_reason` | `plan_safe`, `financially_unsafe`, `policy_prohibited`, `missing_input`, `coverage_withheld`, ... |
| `verdict` | `final` / `qualified` / `withheld` / `none`; withheld/none: figures, no verdict |
| `conditions` | e.g. `COVERAGE_GAP_ACKNOWLEDGED`, `SUPPLIER_AGREEMENT_NOT_CONFIRMED` |
| `coverage`, `missing_inputs` | P-06 view; missing costs |
| `current_plan`, `recommended_plan` | `PlanFigures`: `headline` (target scenario), `scenarios[]` (Normal, Downside, Severe), terms, profit, `policy_violations`, `eligible_to_accept`, `cash_schedule` |
| `minimum_advance` | exact minimum within policy and financially |
| `legacy` | old fields and whether they agree |

### `explicit_terms(engine_input) -> ExplicitTerms`

Converts legacy `order.terms` to an exact plan with the saved advance (0) and no discount
rules, and says so in a notice.

### `fit_order(engine_input, FitRequest, policy=None) -> FitResponse` (`orderfit.fit.v1`)

| `mode` | Request | Result |
|---|---|---|
| `preview` | `advance`, `remaining`, `cost_dates`, `supplier_charges`, `supplier_extension`, `supplier_agreed`, `hypothetical_financing` | the exact plan |
| `minimum_advance` | optional `advance_date` + adjustments | smallest working advance, re-evaluated exactly |
| `recommend` | `alternatives` | bounded `recommend_plans`, on request only |

### `forecast_baseline(ForecastInput) -> BaselineForecast`

See section 4, step 9.

### `ask_orderfit(AskRequest, OrderContext, settings=...) -> AskResponse` (`agent.ask.v2`)

- **Statuses:** `completed`, `needs_clarification`, `unsupported` (`cross_order`,
  `action_request`, `coverage_statement`, `financing`, `installments`, `production_timing`),
  `rejected` (`STALE_CONTEXT`, `STALE_CLARIFICATION`, `WRONG_ORDER`, `UNGROUNDED_VALUE`,
  `OUT_OF_RANGE`, `DATE_IN_PAST`, `NOT_APPLICABLE`, `SUSPICIOUS_INPUT`,
  `TOO_MANY_CLARIFICATIONS`).
- **In every response:** `advisory`, `provenance`, `language`, `changed_saved_input: false`.
- **Languages:** English, Bangla and Banglish.
- **Model use:** a model is consulted only when the grammar cannot read the question.

---

## 7. Routes: existing and proposed

All existing business routes live under `/api/v1/businesses/{business_id}`.

| Route | State | Use |
|---|---|---|
| `GET/POST /orders`, `GET/PATCH /orders/{id}` | **exists** | extend fields for N1/N2 |
| `GET /orders/{id}/review`, `POST /orders/{id}/confirm` | **exists** | snapshot (add coverage, M1) |
| `POST /orders/{id}/evaluations` (202), `POST /operations/{id}/resume`, `GET /operations/{id}` | **exists** | unchanged |
| `GET /evaluations/{id}`, `GET /evaluations/{id}/series` | **exists** | add `summary` (N5) |
| `POST /orders/{id}/accept` | **exists** | extend with the exact schedule (N4) |
| `POST /orders/{id}/whatifs` | **exists** | v1 what-if, keep |
| `GET/PATCH /cash-settings` | **exists** | add `records_coverage` (M1), policy (N3) |
| cash entries, settlements, cheques, cancellations, bundles | **exist** | unchanged |
| `POST /orders/{id}/fit` | **proposed** | `fit_order` |
| `POST /orders/{id}/ask` | **proposed** | `ask_orderfit` |
| `GET /orders/{id}/coverage-requirement` | **proposed** | `required_coverage` |
| `GET /cash-forecast` | **proposed** | `forecast_baseline` |

Proposed routes are read-only. They authenticate, scope to the caller's business, load the
current confirmed snapshot and reject stale versions.

---

## 8. Reference fixtures

`docs/appquest/integration/fixtures/` (README there):
- **`legacy/of01_engine_input.json`:** today's mapper output. Drift-guarded by
  `test_ask_v2.py::test_the_mapper_still_produces_the_legacy_fixture`.
- **`legacy/of01_coverage_states.json`:** the five coverage states.
- **`revised/OF-2841|2839|2836|2832.*.json`:** the prototype's four orders (safe, adjust,
  review, unsafe).
- **`revised/fit_examples.json`:** fitting requests and responses.

Recomputed by `backend/tests/engine/test_integration_fixtures.py`.

**Note:** the revised fixtures use `target_scenario: "base"` with empty stresses, and so do the
Ask v2 tests built on them; see section 11. They show the payload shapes and the Normal-scenario
figures. With the approved Downside target and today's stresses the headline is the Downside
scenario.

---

## 9. Acceptance per step

| Step | Done when |
|---|---|
| M1 | Coverage covering `required_through` gives a final verdict; one day short is withheld; backend and Docker tests green. |
| N1–N2 | Mapper output has `payment_plan` and typed costs; no implicit discount; missing cost → withheld. |
| N3 | `policy` reaches the engine; target Downside by default; Normal, Downside, Severe returned separately. |
| N4 | After acceptance each scheduled flow appears once in the next evaluation; older evaluations stale. |
| N5 | App headline uses `summary.status` / `verdict` only. |
| N6 | Fixture requests give fixture responses through the route. |
| N7 | Both prototype questions in three language styles; stale and cross-order rejected. |
| N8 | Home and Cash show forecast fields; withheld claims never shown as healthy. |

---

## 10. Test status (4 Dec 2026, committed state `6f519c3`)

| Check | Result | Kind |
|---|---|---|
| `ruff check .` (backend) | pass | real |
| Full backend `pytest -q` (no Docker) | **763 passed, 3 failed, 59 skipped** | real |
| — 3 failures | `tests/test_engine_compute.py`: `test_compute_matches_of01_reference_case`, `test_compute_tight_cash_produces_shortfall_and_counter_terms`, `test_fixed_supplier_payment_before_deposit_cannot_be_deferred`. All are P-06 withholding on today's mapper (no coverage). Fixed by M1. | real, **unresolved** |
| — 59 skips | PostgreSQL suites need `ORDERFIT_MOBILE_TEST_DOCKER=1`; **not run**. Expect coverage-related failures there until M1. | not run |
| Agent tests | 220 passed | v1 what-if tests use the **simulated** coverage fixture `records_confirmed`; `test_coverage_boundaries.py` runs without it; v2 tests use inputs with coverage |
| Engine tests and fixtures | pass | real |
| Legacy equivalence | 26/26 identical apart from documented differences | real |

None of these checks used a running API, database, deployed provider or mobile app.

---

## 11. Open items for the product owner

1. **Revised fixtures and Ask v2 tests use the Normal target.**
   - **Approved decision:** Downside by default (ENGINE-0.6.0-HANDOFF, ENGINE-0.7.0-HANDOFF).
     The engine follows `owner.target_scenario` from its input and has no built-in default, so
     no calculation conflicts with the decision.
   - **What doesn't match:** the reference inputs in
     `backend/tests/engine/integration_cases.py` (and the fixtures generated from them) set
     `target_scenario: "base"` with empty stresses. Their summaries and the Ask v2 test figures
     are therefore Normal-scenario results.
   - **Decision needed:** whether to regenerate them with Downside and today's stresses. That
     would change the reference figures and needs a reviewed fixture update; it is not done
     here.
2. **Acceptance eligibility.** Today `accept_order` accepts only `accept_as_is` / `safe`.
   Step 6 keeps that rule through `eligible_to_accept`. Accepting qualified verdicts is a
   product decision.
