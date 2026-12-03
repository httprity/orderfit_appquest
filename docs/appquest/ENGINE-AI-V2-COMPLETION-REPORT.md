# Financial Engine and AI v2: completion report (for review)

**Author:** Samprity (Financial Engine & AI). **Date:** 4 Dec 2026.
**Branch:** `dev/financial-ai` (13 commits ahead of `origin/dev/financial-ai`; `origin/main`
fully contained). **Nothing in this work is committed, pushed, merged or deployed.**
Scope is frozen: no further feature work.

## 1. Versions

| Component | Version |
|---|---|
| Financial engine | `engine-0.8.0` (no calculation change in this round) |
| Summary contract | `orderfit.summary.v1` |
| Order-fitting contract | `orderfit.fit.v1` |
| Ask OrderFit | `agent.ask.v2`, prompt `ask.mobile.v2` |
| What-if v1 (unchanged) | `agent.whatif.v1`, prompt `whatif.mobile.v1` |

## 2. Completed capabilities

Engine helpers (`engine/integration.py`, `engine/fitting.py`), all pure functions:
- `required_coverage`: the exact records date an order or plan needs (P-06 method, never
  invented or acknowledged).
- `summarize`: one frontend conclusion (status, verdict, conditions, figures, policy,
  coverage, eligibility, minimum advance). Flags where the legacy grid fields disagree.
- `explicit_terms`: the saved terms of today's mapper output as an exact plan, without the
  implicit advance discount (stated in a notice).
- `fit_order`: exact-plan preview, exact minimum advance (within policy and financially),
  supplier date and charge changes, hypothetical financing, and the bounded `recommend_plans`
  search on request only. No production staging, milestones or early collection.
- Reference fixtures: legacy OF-01 (five coverage states) and the prototype's four orders,
  with fitting examples (`docs/appquest/integration/fixtures/`).

Ask OrderFit v2 (`agent/ask*.py`, `agent/language.py`): order-specific; the saved and changed
terms are each evaluated exactly; covers:
- arbitrary advance (% or amount, with or without a date), payment dates and delays,
  supplier cost and date, the v1 what-ifs, up to six combined changes;
- English, Bangla and Banglish (Bangla numerals). Both prototype questions work in all three:
  10% upfront → ৳4,500 above reserve; supplier +5% → ৳5,77,000 on 21 Dec, ৳73,000 below;
- multi-turn clarification held by the client;
- stale-context and cross-order rejection; refusals for actions, records statements,
  financing (deferred), installments and production timing;
- policy, coverage and missing-cost warnings; no verdict when the engine withholds;
- numeric grounding; original vs hypothetical comparison; no mutation (hash-checked);
- live / recorded / template / mock provenance, using the existing provider layer only.

The agent package keeps its dependency boundary: it does not import the backend services. The
backend passes the engine input it maps itself.

## 3. Test results (local, this checkout)

| Check | Result |
|---|---|
| `ruff check .` (backend) | pass |
| Full backend `pytest -q` | **763 passed, 3 failed, 59 skipped** |
| Agent suite | 220 passed |
| Legacy equivalence | 26 / 26 identical apart from documented differences (version, null fields, P-06 gate, 0.6.0+ assessment) |

**Real vs simulated:**
- **The 3 failures are real and unresolved.** They are in Pantha's
  `tests/test_engine_compute.py`. They fail because his mapper sends no records-coverage
  date, so P-06 withholds the verdict ("Cash records are not confirmed as complete … through
  2027-01-27"). Fix: M1 below. I did not modify those tests.
- **The 59 skips** are PostgreSQL suites that need Docker (`ORDERFIT_MOBILE_TEST_DOCKER=1`).
  They were **not run**. Expect further coverage-related failures there until M1.
- **The v1 what-if tests use a simulated M1.** `tests/agent/test_whatif_engine.py` uses the
  `records_confirmed` fixture, which adds only a coverage date to the mapper output. Without
  it, those 12 tests get `NEEDS_INPUT`, which `test_coverage_boundaries.py` checks.
- **The v2 and engine tests do not need the fixture.** Their engine inputs carry their own
  coverage statement.
- **Not run or verified:** no API route, database, deployed provider, live model or mobile app
  was exercised.

## 4. Known limitations

- On real backend data, every verdict is withheld until M1 ships. The engine and AI behave
  correctly; they will not guess coverage.
- The grammar covers common phrasings. Anything it cannot read gets a clarification, or goes
  to the model in live mode. The live model path is tested only with simulated providers.
- A date without a year means the next such date on or after the evaluation date.
- Engine notices are translated into Bangla only for known codes; other notices stay English.
- Financing questions are refused in Ask OrderFit (deferred). Order fitting can preview
  hypothetical financing.
- Several supplier payments: a supplier amount change asks for a percentage instead.

## 5. Integration work

**Mandatory (no verdict without it):**
1. **M1** (Pantha + Tayeb): records-coverage date. Add a column on `mobile.business` that
   bumps `financial_revision`, a cash-settings field, freeze it in the snapshot, and add five
   mapper lines.
2. **M1-tests** (Pantha): give test snapshots a coverage date. This clears the 3 failures and
   the Docker-suite equivalents.
3. **M2** (Pantha): show qualified verdicts as qualified. Required only if gap
   acknowledgement (phase B) ships.

**Required for the revised product:**
- **N1:** explicit payment terms (advance, advance date, remaining date). This removes the
  implicit discount and the hardcoded 7-day lead.
- **N2:** missing vs zero costs.
- **N3:** policy as a business setting; target scenario Downside by default (approved), with Normal, Downside and Severe returned separately.
- **N4:** accepted orders store their exact cash schedule as obligations.
- **N5:** return `summarize` with evaluations.
- **N6:** live order-fitting route and screen (replace the mock).
- **N7:** Ask OrderFit v2 route and chat screen.

**Optional or deferred:** R3 event provenance; the recommend mode in the UI; financing in Ask;
installments; chat persistence.

**Product audit re-check:** all seven issues are still present in the backend and app code
(integration guide, section 3). None is resolved by passing tests.

## 6. Handover instructions

**Pantha (backend):**
1. Read `docs/appquest/INTEGRATION-GUIDE.md` sections 1–6.
2. Do M1 (section 4.1) and update `tests/test_engine_compute.py` snapshots with a coverage
   date.
3. Run `uv run --locked pytest -q` and the Docker suites with `ORDERFIT_MOBILE_TEST_DOCKER=1`.
4. Then N1–N5 (sections 4.2–4.3). Check against `fixtures/revised/*.input.json`.
5. Add the fit and ask routes (section 6). Authorize and tenant-check first, reject stale
   versions, build `engine_input` with `_to_engine_input`, and never write anything.
6. Keep the exactly-once rules (section 1). Do not run `engine/ledger.py` in production.

**Tayeb (mobile):**
1. Add one cash-settings date field, "My cash records are complete through" (M1).
2. Read `summary.status` / `summary.verdict`. With withheld or none, show no Safe/Unsafe word.
3. Replace the order-fitting mock with the fit route. Remove `stage_production`,
   `work_milestone` and `collect_receivable`.
4. Ask chat: send `pending` back, show `options` as chips, and render `answer`, `warnings`,
   `notices` and `advisory` as given. Compute nothing.
5. Add the order form fields for N1 and N2.

**Sazid (deployment):**
1. No new services, providers or environment variables. Ask v2 uses the existing
   `ORDERFIT_MOBILE_AI_*` settings (`template` mode works with no key).
2. After Pantha's routes land, deploy as usual. For live mode, use the existing key and
   model settings.
3. Smoke-check the two prototype questions.
4. `short_summary` stays ASCII ≤160 for SMS/USSD.

## 7. Changed files (all uncommitted)

**This round (Engine and AI scope only):**

New:
- `backend/orderfit_mobile/agent/ask.py`
- `backend/orderfit_mobile/agent/ask_answer.py`
- `backend/orderfit_mobile/agent/ask_changes.py`
- `backend/orderfit_mobile/agent/ask_contracts.py`
- `backend/orderfit_mobile/agent/ask_grammar.py`
- `backend/orderfit_mobile/agent/language.py`
- `backend/orderfit_mobile/agent/prompts/ask.system.md`
- `backend/orderfit_mobile/engine/integration.py`
- `backend/orderfit_mobile/engine/fitting.py`
- `backend/tests/agent/test_ask_v2.py`
- `backend/tests/agent/test_ask_language_grammar.py`
- `backend/tests/engine/integration_cases.py`
- `backend/tests/engine/generate_integration_fixtures.py`
- `backend/tests/engine/test_integration_fixtures.py`
- `backend/tests/engine/test_integration_helpers.py`
- `docs/appquest/INTEGRATION-GUIDE.md`
- `docs/appquest/INTEGRATION-IMPACT-v0.4-v0.8.md`
- `docs/appquest/ai-agent/ASK-V2.md`
- `docs/appquest/integration/` (fixtures and README)
- this report

Modified:
- `backend/orderfit_mobile/agent/__init__.py` and `llm.py` (prompt spec; v1 unchanged)
- `backend/orderfit_mobile/engine/__init__.py` (exports)
- `backend/tests/agent/conftest.py` (the `records_confirmed` fixture)
- `backend/tests/agent/test_whatif_engine.py` (uses that fixture)
- `docs/appquest/ai-agent/README.md`, `STATUS.md` and `HANDOFF.md`

**Earlier uncommitted engine 0.7/0.8 work preserved as is:** `engine/*.py` modifications,
new engine modules (compose, discover, exposure, forecast, ledger, provenance, revision) and
their tests, `ENGINE-0.8.0-HANDOFF.md`, `ENGINE-MIGRATION.md` and `FINANCIAL-METHODOLOGY.md`.

**Untouched:** the guard `tests/agent/test_agent_boundaries.py` (restored to its committed
state), `services/`, `api/`, migrations, `mobile/` and deployment files.

**Awaiting your decision:** whether to commit, how to split the commits, and whether to push
`dev/financial-ai`.
