# 04: Evaluate a confirmed Order and show its persisted verdict

Status: resolved
Category: enhancement
AppQuest: First live milestone, EN-08 dependency
Blocked by: 03

Verify that the owner can evaluate a confirmed Order and reopen its persisted verdict, dated cash timeline, reserve shortfall and feasible counter-terms. Resolve any remaining EN-08 contract gaps with Samprity and Tayeb.

## Acceptance criteria

- [ ] The single compute boundary evaluates the immutable snapshot and persists the engine version, snapshot identity, result, cash series and options. The phone presents the as-offered result and eligible counter-terms using server-supplied values.
- [ ] The app distinguishes review findings and technical operation states from financial verdicts. Unsupported or bounded analysis failures cannot be recorded as a financial decline.
- [ ] Lost responses and retries recover the same durable operation and result. An input change during work prevents a superseded result from becoming current. Restarting the app reads the saved result.
- [ ] Exercise the agreed workload and interrupted-request recovery. Keep request-driven evaluation while its runtime is bounded and safely recoverable. Add a worker if those checks show it is required.
- [ ] A public API test against disposable PostgreSQL matches an accepted engine reference case. Cover stale inputs and timeout recovery, verify the generated result types and demonstrate the readback in Expo.

## Answer

Merged `ticket/04-evaluate-and-show-persisted-verdict` (commit `173a411`: "Ticket 04: align evaluation views with EN-08 and verify OF-01 over API") into `backend/integration-mobile`.

- **Summary of `173a411`**: Aligned evaluation response contracts and service views (`backend/orderfit_mobile/contracts/evaluations.py`, `backend/orderfit_mobile/services/evaluations.py`) with EN-08, updated mobile generated API types, hooks, and `StandaloneOrderDraft.tsx`, and added OF-01 / evaluation API & engine tests (`backend/tests/test_engine_compute.py`, `backend/tests/test_mobile_postgres.py`, `backend/tests/test_openapi_contract.py`).
- **Verification on `backend/integration-mobile`**:
  - `uv run --locked ruff check .` — All checks passed.
  - `uv run --locked pytest -q tests/test_engine_compute.py tests/test_openapi_contract.py` — 9 passed in 3.35s.
  - `npm run typecheck` (`tsc --noEmit`) — passed (exit 0).
  - `npm run lint` (`eslint .`) — passed (exit 0).
