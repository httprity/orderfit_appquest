# Financial engine migration report (Phase 1)

**Date:** 2026-11-25 · **Branch:** `dev/financial-ai` (from `main` at `fe5ad46`) ·
**Owner:** Samprity (Financial Engine & AI).
**Reference:** [FINANCIAL-METHODOLOGY.md](../../architecture/orderfit/FINANCIAL-METHODOLOGY.md).

## Outcome

`engine-0.2.1` now lives in `backend/orderfit_mobile/engine/` as well as
`backend_legacy/orderfit/engine/`.

- **No formula changed.** The only edit is the package name in import lines
  (`orderfit.engine` → `orderfit_mobile.engine`). After normalising that name, all 17
  source files are identical to the legacy ones.
- **Outputs are identical.** For all 22 reference cases and 4 audit inputs, the complete
  `Result` serialises to the same bytes in both packages: calculator version, input hash,
  decision, every candidate, daily series, event and diagnostic. The calculator version
  therefore stays **`engine-0.2.1`**.
- **None of the audit's potential issues (P-01…P-13) was resolved.** The audit tests pin
  the current behaviour of P-02, P-04 and P-09 explicitly, so a later fix has to change
  them on purpose.
- **Nothing outside the engine calls it yet.** The compute boundary waits for Pantha's
  `ConfirmedInputV1` contract (see the
  [EN-08 proposal](../../appquest/proposals/EN-08-financial-result-contract.md), section 5).

## How it was ported

1. Each file in `backend_legacy/orderfit/engine/` was copied with one substitution:
   `orderfit.engine` → `orderfit_mobile.engine` (53 import lines).
2. Check: every new file, with the name substituted back, `diff`s clean against its legacy
   original (17 of 17).
3. Engine tests in `backend_legacy/tests/engine/` were copied with the same substitution.
4. New tests: engine boundaries (6) and the independent audit cases H1–H8 (8 tests,
   32 checks).
5. `backend/tests/engine/check_legacy_equivalence.py` runs both engines on the same inputs
   and compares the results byte for byte.

## Checks run (2026-11-25, Windows, Python 3.12.13, uv `--locked`)

| Check | Where | Result |
|---|---|---|
| Full mobile backend suite: `uv run --locked pytest -q` | `backend/` | **117 passed**: 115 engine tests plus the 2 existing health tests |
| Ruff: `uv run --locked ruff check .` | `backend/` | All checks passed (with the scoped E501 exemption below) |
| Legacy equivalence: `PYTHONPATH=../backend_legacy uv run --locked python tests/engine/check_legacy_equivalence.py` | `backend/` | **26 of 26 results byte-identical** |
| Legacy suite, unchanged code: `uv run --locked --extra dev pytest -q tests/engine tests/test_architecture.py` | `backend_legacy/` | 108 passed (run before the port; legacy files are untouched) |
| Reference oracle: `reference_engine.py --check`; `selftest.py` | `docs/architecture/orderfit/fixtures/` | 22 cases, 0 problems; 0 failures (oracle is standalone and unchanged) |

### Test accounting against the legacy 108

| Legacy suite | Legacy tests | Ported to `backend/tests/engine/` | Result on the new package |
|---|---:|---:|---|
| `test_reference.py` (22 goldens + 25 named strategies) | 47 | 47 | 47 passed |
| `test_independent.py` | 30 | 30 | 30 passed |
| `test_money.py` | 17 | 17 | 17 passed |
| `test_edges.py` | 7 | 7 | 7 passed |
| `test_architecture.py` | 4 | rewritten as `test_engine_boundaries.py` (6) | 6 passed |
| `test_compute_adapter.py` | 3 | **not ported**: imports `ConfirmedInputV1` and `compute` | blocked on Pantha's contract |
| **Total** | **108** | **101 unchanged + 6 rewritten** | |
| New: `test_audit_hand_cases.py` (H1–H8) | – | 8 tests, 32 checks | 8 passed |

So **105 of the 108** legacy tests now run against `orderfit_mobile.engine`:

- 101 are unchanged.
- The 4 architecture tests are kept in spirit within the 6 new boundary tests.
- 3 compute-adapter tests are blocked on the contract.

Engine tests on the new package: 101 + 6 + 8 = **115**. Add the 2 existing health tests,
and that makes the full suite of **117**.

## Independence of the engine

`backend/tests/engine/test_engine_boundaries.py` reads every engine file's imports:

| Test | What it proves |
|---|---|
| `test_engine_imports_only_allowed_modules_and_itself` | Only `__future__`, `copy`, `dataclasses`, `datetime`, `decimal`, `hashlib`, `json`, `typing`, `pydantic`, `pydantic_core` and the engine itself. There is no `os`, `time`, `random`, `socket`, `http`, `urllib`, `subprocess`, `sqlite3`, SQLAlchemy, psycopg, FastAPI, httpx or AI SDK. This is stricter than the legacy rule, which allowed any standard-library module. |
| `test_engine_never_imports_other_backend_layers` | No `orderfit_mobile.api`, `config`, `applink`, `agent`, `store`, `services`, `workflow` or `contracts`; no relative imports |
| `test_engine_reads_no_clock_environment_or_randomness` | No `.now`, `.today`, `.utcnow`, `getenv`, `environ`, `urandom` or `time_ns` |
| `test_only_the_compute_boundary_calls_engine_analyse` | No module outside the engine reaches `analyse` or `calculate`. The allow-list is empty until the compute boundary lands. |
| `test_entry_point_detector_catches_every_import_spelling` | The detector itself catches all six import spellings |
| `test_no_module_imports_an_ai_sdk_yet` | No AI provider SDK anywhere in `orderfit_mobile` |

Applink is covered twice: the general layer rule and the explicit allow-list. The legacy
`tests/test_applink_scaffold.py` rule is therefore enforced for the new package.

## Decisions taken during the port

| Decision | Why | Who should confirm |
|---|---|---|
| Scoped Ruff exemption: `E501` ignored for `orderfit_mobile/engine/*` and `tests/engine/*` in `backend/pyproject.toml` | The legacy project ignores `E501` everywhere; reflowing 24 long lines would break the byte-for-byte equivalence evidence | Pantha (shared `pyproject.toml`) |
| `pydantic` **not** added as an explicit dependency | It is already locked through FastAPI and pydantic-settings; adding it changes `uv.lock`, which is shared | Pantha; recommended follow-up |
| Equivalence script kept as a manual check, not a pytest test | It needs `backend_legacy` on `PYTHONPATH`, and the mobile backend must not depend on the legacy package | – |
| `test_compute_adapter.py` not ported | It tests the `ConfirmedInputV1` → `EngineInput` boundary, which does not exist in the new backend | Samprity after Pantha's contract |

## Not verified

- Linux or the Docker image: the backend image build was not run. The engine adds no
  dependency, and `packages = ["orderfit_mobile"]` already includes the new subpackage.
- Any API, database or app integration: nothing calls the engine yet.
- Financial correctness beyond the audit: see the methodology's approval note. This is a
  working reference, not a certification.

## Files changed

| File | Change |
|---|---|
| `backend/orderfit_mobile/engine/` (17 files: `__init__`, `analyse`, `constants`, `diagnostics`, `evaluation`, `events`, `financing`, `horizon`, `models`, `money`, `options`, `rank`, `stress`, `timeline`, `tolerance`, `utilities`, `validation`) | **New.** Ported engine, import names only |
| `backend/tests/engine/__init__.py`, `reference_adapter.py`, `test_reference.py`, `test_independent.py`, `test_money.py`, `test_edges.py` | **New.** Ported legacy tests, import names only |
| `backend/tests/engine/test_engine_boundaries.py` | **New.** Engine independence tests |
| `backend/tests/engine/test_audit_hand_cases.py` | **New.** H1–H8, 32 checks |
| `backend/tests/engine/check_legacy_equivalence.py` | **New.** Manual byte-equivalence check |
| `backend/pyproject.toml` | Scoped Ruff `E501` exemption (6 lines) |
| `docs/architecture/orderfit/FINANCIAL-METHODOLOGY.md` | **New** (audit). P-01 wording corrected: the legacy contract does declare `interest_method: "flat_term"` |
| `docs/appquest/proposals/EN-08-financial-result-contract.md` | **New.** Contract proposal for review |
| `docs/appquest/ENGINE-MIGRATION.md` | **New.** This report |
| `docs/appquest/FINANCIAL-ISSUES-PLAN.md` | **New.** Implementation plan for the audit findings |
| `docs/appquest/tasks.json`, `TASKS.html`, `README.md` (progress section) | EN-08 marked in progress (generated by `scripts/tasks.py`) |

Not touched:

- `backend_legacy/`
- `mobile/`
- `backend/orderfit_mobile/api/` and `config.py`
- `backend/migrations/`
- any shared contract file
- `uv.lock`

## Later change

`engine-0.3.0` (2026-11-26) adds EN-07 cheque dishonours. Without dishonour inputs, the outputs and input hashes are still identical to `engine-0.2.1`; only the calculator version and a null `dishonours` field differ (see `check_legacy_equivalence.py` and the [EN-07 handoff](../../appquest/EN-07-BE10-HANDOFF.md)).

`engine-0.4.0` (2026-11-26) adds EN-06 order cancellations. Without cancellation inputs, outputs and input hashes are identical to `engine-0.3.0`; only the calculator version and a null `cancellations` field differ (see the [EN-06 handoff](../../appquest/EN-06-BE-HANDOFF.md)).

`engine-0.5.0` (2026-12-03, `dev/financial-ai`, not merged) adds P-06 cash-record coverage. Cash figures and input hashes are unchanged; verdicts are withheld (`needs_input`, calculated verdict kept in `calculated_decision`) or qualified until the owner confirms or acknowledges the records. It must not be released before the backend and app integration (see the [P-06 handoff](../../appquest/P-06-COVERAGE-HANDOFF.md)).

`engine-0.6.0` (2026-12-03, `dev/financial-ai`, not merged) adds explicit payment terms, missing versus zero costs, business policy, the separated `assessment` and the exact-plan evaluator `evaluate_plan`. Legacy inputs keep identical figures and hashes (see the [engine-0.6.0 handoff](ENGINE-0.6.0-HANDOFF.md)).

`engine-0.7.0` (2026-12-03, `dev/financial-ai`, not merged) adds the exact minimum advance, policy-aware alternatives, supplier adjustments, P-08, hypothetical financing and the sourced cash schedule. Legacy inputs keep identical figures and hashes (see the [engine-0.7.0 handoff](ENGINE-0.7.0-HANDOFF.md)).

`engine-0.8.0` (2026-12-04, `dev/financial-ai`, not merged) adds the business ledger (opening-cash semantics, posted transactions, settlement, reversals), event identity and provenance, the business-wide baseline and confirmed-order re-evaluation inputs, the baseline-only forecast, evaluation freshness, per-cost overrun exposure and bounded combined-plan discovery. Legacy inputs keep identical figures and hashes; costs of category `other` are now stressed by a cost overrun unless declared fixed (see the [engine-0.8.0 handoff](ENGINE-0.8.0-HANDOFF.md)).

## Next phase

1. Tayeb and Pantha review the [EN-08 proposal](../../appquest/proposals/EN-08-financial-result-contract.md).
2. When `ConfirmedInputV1` lands in `backend/orderfit_mobile/contracts/`: port the compute
   boundary and its 3 tests, then add the agreed fields in a jointly reviewed PR.
3. Work the [financial issues plan](FINANCIAL-ISSUES-PLAN.md) in its priority order.
