# AI agent (BE-09) integration handoff

**From:** Samprity, 2026-11-27. **Agent:** `backend/orderfit_mobile/agent/` (schema
`agent.whatif.v1`, prompt `whatif.mobile.v1`, engine `engine-0.4.0`).
**Done when (BE-09):** a what-if from the app shows the "AI live" provenance badge. That
needs the three integration steps below; the agent itself is ready and tested.

> **v2:** the Ask OrderFit v2 route, contract and mobile steps are in the consolidated
> [Integration guide](../INTEGRATION-GUIDE.md) (sections 5.5, 6 and 7) and [ASK-V2.md](ASK-V2.md).
> This page remains the v1 handoff.

---

## Pantha: API route

### Call

```python
from orderfit_mobile.agent import AgentContext, AgentSettings, WhatIfRequest, run_what_if

settings = AgentSettings()  # reads ORDERFIT_MOBILE_AI_*; build once per process
response = run_what_if(
    body.question,
    snapshot_payload,             # dict: the stored confirmed snapshot payload (see below)
    settings=settings,
    context=AgentContext(business_id=business_id, order_id=order_id, request_id=req_id),
    series="updated",             # "updated" | "both" | "none"
    series_scenarios=("base",),   # add "downside", "severe" if the screen needs them
)
return response                   # WhatIfResponse (pydantic), already JSON-ready
```

`run_what_if` is synchronous, pure and side-effect free: no database, no writes, no
Applink. It calls `services.evaluations.compute_order_evaluation` twice (original and
changed). Typical cost is two evaluations plus, in live mode, one provider call bounded by
`timeout_seconds × max_attempts` (default 20 s × 2). Run it in the request thread pool
(FastAPI `def` route) or a worker; it is safe to call concurrently.

### Proposed route (yours to own and adjust)

`POST /api/v1/businesses/{business_id}/orders/{order_id}/whatifs`

Request body: `WhatIfRequest` from `orderfit_mobile.agent`:

```json
{"question": "What if my customer pays only 10% advance?",
 "snapshot_id": "…", "expected_input_version": 3, "expected_financial_revision": 7}
```

Route responsibilities (the agent does **not** do these):

1. Bearer auth (BE-01) and tenant scope for `business_id` (RLS / `set_scope`).
2. Load the order's **current confirmed** snapshot payload (`mobile.input_snapshot.payload`
   for `confirmed_snapshot_id`), the same document `start_and_run_evaluation` passes to
   `compute_order_evaluation`. Reject with 409 `STALE_EVALUATION` if `snapshot_id`,
   `expected_input_version` or `expected_financial_revision` do not match.
3. Call `run_what_if` and return its JSON with HTTP 200 for every agent status.
4. Optional: store question hash, status, provenance and `scenario_snapshot_sha256` in
   your audit log. Never store the provider key. A what-if never changes the order.

Status → HTTP suggestion: all agent statuses are HTTP 200 (`completed`,
`needs_clarification`, `unsupported`, `rejected`, `failed`); only auth (401/403), tenant
(404) and freshness (409) are route errors. Validation of the body itself is 422.

### Error fields

`response.error = {code, message}` for `rejected` (`INVALID_QUESTION`,
`INSTRUCTION_REJECTED`) and `failed` (engine codes such as `NEEDS_INPUT`,
`UNSUPPORTED_INPUT`, `BLOCKED_DATA_CONFLICT`, `ANALYSIS_LIMIT`, from
`EvaluationNonVerdictError`). `needs_clarification` and `unsupported` use
`response.clarification` for the owner-facing text.

### Notes

- The agent imports `compute_order_evaluation` from your service lazily. If you rename or
  change its signature, please tell me; `tests/agent/test_whatif_engine.py` will catch it.
- `tests/agent/test_changes_and_templates.py::test_deposit_grid_matches_the_evaluation_service`
  reads `_to_engine_input` to keep the agent's advance list equal to yours.
- Related: [NOTE-RECEIVABLE-CERTAINTY-FOR-PANTHA.md](../NOTE-RECEIVABLE-CERTAINTY-FOR-PANTHA.md),
  [EN-06-BE-HANDOFF.md](../EN-06-BE-HANDOFF.md).

---

## Tayeb: what-if screen

### Response contract (`agent.whatif.v1`)

| Field | Type | Use |
|---|---|---|
| `status` | `completed` \| `needs_clarification` \| `unsupported` \| `rejected` \| `failed` | Which state to show |
| `provenance` | `live` \| `recorded` \| `template` \| `mock` | **Badge:** show "AI live" only when `live` |
| `language.fallback_code` | string \| null | Optional small note: AI was unavailable, built-in rules answered |
| `interpretation` | string[] | "We checked: …" list (plain English) |
| `applied_changes` | `{kind, value, description}[]` | Chips; `value` is days, signed basis points or minor units by kind |
| `clarification` | string \| null | Show as the assistant's question/answer for `needs_clarification` and `unsupported` |
| `error` | `{code, message}` \| null | For `rejected` / `failed` |
| `original`, `updated` | `AssessmentView` \| null | EN-08 fields: `decision`, `risk_level`, `as_is`, `counter_terms`, `baseline`, `recommended_option_key`, `minimum_change`, `alerts`, `assumptions`, `focus_option_key`, `focus_series` |
| `comparison` | `ComparisonView` \| null | Before/after table: lowest cash, funding gap, shortage days, feasibility per scenario; risk, decision, profit |
| `explanation` | string[] | Plain-language result (all figures from the engine) |
| `short_summary` | string ≤ 160 | One-line card text (also fits an SMS/USSD screen) |
| `warnings` | `{code, message}[]` | Show non-blocking notes (e.g. `DEPOSIT_OPTION_NOT_LISTED`, `AI_FALLBACK`) |

Money fields are minor-unit strings (BDT × 100), exactly as in the evaluation screens.
`updated.focus_series.base` uses the same `CashSeriesPointView` as the existing chart, so
the chart component can be reused; `focus_option_key` says which plan it belongs to
(`accept_as_is` or e.g. `dep10`).

### Badge rule

```
provenance == "live"      → "AI live"
provenance == "recorded"  → "AI (recorded)"   (demo/testing only)
provenance == "template"  → no badge, or "Built-in rules"
provenance == "mock"      → never appears from the real API
```

### Mock payloads

[`samples/`](samples/): `completed-template.json`, `completed-advance-template.json`,
`completed-live-fallback.json` (live configured, provider timed out → `template` with
`fallback_code: TIMEOUT`), `needs-clarification.json`, `unsupported.json`,
`rejected.json`, `failed.json`. Each file is `{question, response}`; series are cut to 10
points (`series_points_in_full_response` gives the real count). There is no genuine `live`
sample yet; a live response has the same shape with `provenance: "live"` and
`language.model` / `language.response_id` set.

### EN-08

The financial blocks are the existing EN-08 views unchanged (`risk_level`,
`counter_terms`, cash series, `minimum_change`). EN-08 is not closed until you confirm
these fields work for your screens.

---

## Sazid: configuration and deployment

Example file without secrets: [ai.env.example](ai.env.example).

| Variable | Required | Default | Notes |
|---|---|---|---|
| `ORDERFIT_MOBILE_AI_MODE` | no | `template` | `template`, `recorded` or `live`. Production demo: `live` |
| `ORDERFIT_MOBILE_AI_PROVIDER` | no | `openai_compatible` | Only adapter: OpenAI-compatible `POST {base}/chat/completions` with JSON output |
| `ORDERFIT_MOBILE_AI_API_KEY` | live | — | Secret store only. Never in Git, logs or the app bundle |
| `ORDERFIT_MOBILE_AI_BASE_URL` | live | — | Must be `https://…` (e.g. `https://api.openai.com/v1`) |
| `ORDERFIT_MOBILE_AI_MODEL` | live | — | A model that supports JSON output (`response_format: json_object`) |
| `ORDERFIT_MOBILE_AI_TIMEOUT_SECONDS` | no | `20` | Per attempt, max 60 |
| `ORDERFIT_MOBILE_AI_MAX_ATTEMPTS` | no | `2` | 1–3; only timeouts, 429 and 5xx are retried, with short back-off |
| `ORDERFIT_MOBILE_AI_MAX_OUTPUT_TOKENS` | no | `800` | |
| `ORDERFIT_MOBILE_AI_RECORDINGS_DIR` | recorded | — | Folder of captured answers |
| `ORDERFIT_MOBILE_AI_CAPTURE_DIR` | no | — | Leave unset in production unless capturing for replay |

The backend needs outbound HTTPS to the provider host. If live is misconfigured or the
provider is down, answers still work (template) and say so; nothing crashes.

### Deployment check

1. Set the variables in the backend service's secret store (not the Expo app).
2. On the server: `uv run --locked python -m orderfit_mobile.agent.cli --mode live -q "What if payment is delayed by 15 days?"`
   The first stderr line shows the settings without the key; the output must say
   `Provenance: live` and show a model and response id. `Provenance: template` with
   `AI fallback: AUTH|NOT_CONFIGURED|TIMEOUT` names the problem.
3. After Pantha's route is live: one what-if from the app shows the "AI live" badge
   (BE-09 evidence).
