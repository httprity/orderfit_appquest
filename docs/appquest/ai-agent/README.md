# OrderFit AI agent (BE-09): architecture and local guide

**Owner:** Samprity (Financial Engine & AI). **Code:** `backend/orderfit_mobile/agent/`.
**Status:** standalone agent implemented and tested; not yet connected to an API route, the
app or a deployed provider key. See [STATUS.md](STATUS.md) and [HANDOFF.md](HANDOFF.md).

> **Ask OrderFit v2** (order-specific, exact plans, English / Bangla / Banglish) is described in
> [ASK-V2.md](ASK-V2.md). This page describes v1 (`run_what_if`), which is unchanged.

## What it does

The owner asks a what-if question about one confirmed order ("What if my customer pays
only 10% advance?"). The agent turns it into typed scenario changes, applies them to a
**copy** of the confirmed snapshot, runs the **same** evaluation pipeline the app already
uses, and returns the original and changed results side by side with a plain-language
explanation. It is advisory only: it never writes, approves, accepts, cancels or sends.

## Data flow

```
question + confirmed snapshot payload
  │
  ├─ guards.scan ──────────── injection / action / other-tenant request → status "rejected"
  │
  ├─ llm.propose ──────────── template grammar | recorded capture | live provider | mock
  │      returns ModelIntent: changes | clarify | unsupported   (+ honest provenance)
  │
  ├─ changes.validate ─────── typed, ranged, numbers grounded in the question, no conflicts
  │      (a failing model proposal gets one template second opinion, else "needs_clarification")
  │
  ├─ changes.apply ────────── deep copy only; whitelisted fields only
  │
  ├─ services.evaluations.compute_order_evaluation(original)   ┐ the single compute boundary
  ├─ services.evaluations.compute_order_evaluation(changed)    ┘ (engine-0.4.0, unchanged)
  │
  └─ compare + explain ────── EN-08 fields, deltas, grounded sentences, ≤160-char summary
```

### Modules

| File | Responsibility |
|---|---|
| `whatif.py` | Public entry point `run_what_if`; orchestration and response building |
| `contracts.py` | `agent.whatif.v1` request/response models; reuses EN-08 views from `contracts/evaluations.py` |
| `llm.py` | The only module that calls a model; modes, fallback, capture/replay, provenance |
| `provider.py` | `OpenAICompatibleProvider` (stdlib HTTPS, timeouts, bounded retries) and `MockProvider` |
| `settings.py` | `ORDERFIT_MOBILE_AI_*` environment configuration |
| `changes.py` | Supported change kinds, validation, grounding, application to the snapshot copy |
| `templates.py` | Deterministic grammar (template provenance) |
| `guards.py` | Injection scan, question number extraction, clarification safety |
| `explain.py` | Plain-language sentences and the short summary from engine fields |
| `prompts/whatif.system.md` | System prompt (versioned `whatif.mobile.v1`) |
| `cli.py` | Developer console |
| `samples/` | Synthetic OF-01 snapshot and mock replies for the CLI |

### The engine stays the source of truth

- The agent never imports `engine.analyse`; `tests/engine/test_engine_boundaries.py` still
  allows only `services/evaluations.py` to reach it. The agent calls that service's pure
  `compute_order_evaluation(snapshot_payload)`, so initial assessment and what-if share
  one confirmed-input pipeline (repository rule).
- A what-if is expressed as a change to the confirmed snapshot. Tests prove the agent's
  result equals a direct `compute_order_evaluation` of a hand-edited snapshot.
- An advance (deposit) is not a snapshot field: the engine already evaluates advances of
  0, 10, 20, 25, 30, 40 and 50 %, so the agent selects that plan from the engine's options
  and says so if the engine did not list it.
- Explanations only format engine figures (a test checks every number).

### Supported changes

customer pays N days late · customer pays N days after the order · customer advance % ·
supplier cost up/down % or to an amount · supplier paid N days later · safety reserve
up/down % or to an amount · order value up/down % or to an amount · other customers pay N
days late. Several may be combined (no repeats or conflicts).

Not supported (answered honestly as `unsupported`): instalments, production or delivery
timing, loans/financing, and actions such as accept, cancel or send. Missing numbers
("reduce my reserve") produce a clarifying question. Months are never converted to days.

### Provider abstraction and modes

| Mode (`ORDERFIT_MOBILE_AI_MODE`) | Behaviour | Provenance |
|---|---|---|
| `template` (default) | Deterministic grammar, no network | `template` |
| `recorded` | Replays a genuine capture from `ORDERFIT_MOBILE_AI_RECORDINGS_DIR`; anything missing or hand-written falls back | `recorded` or `template` |
| `live` | Calls the configured OpenAI-compatible provider; any failure falls back | `live` or `template` |
| mock (tests/CLI only) | `MockProvider` injected in code; not an environment value | `mock` |

`live` is set only when a real provider answered **and** the answer passed validation.
Every fallback carries `language.fallback_code` (`TIMEOUT`, `RATE_LIMIT`, `AUTH`,
`NOT_CONFIGURED`, `INVALID_OUTPUT`, `UNGROUNDED_VALUE`, `RECORDING_NOT_FOUND`, ...) and an
`AI_FALLBACK` warning. Live answers can be captured (`ORDERFIT_MOBILE_AI_CAPTURE_DIR`) for
later replay; captures store a hash of the question, never the question text or the key.

### Security boundaries

- API key only from the backend environment (`SecretStr`), never logged, returned or sent
  to the app; `https` base URL required (localhost allowed for tests).
- The question is untrusted. Injection, action and other-tenant requests are rejected
  before any provider call. The model can only propose typed changes; it cannot touch
  identity fields, opening cash, postings, cheques or other businesses' data.
- Every proposed number must appear in the question (with explicit units only), so the
  model cannot invent a refund, reserve or delay.
- The agent does not authenticate anyone. The route that calls it must enforce Bearer
  auth, tenant scope and snapshot freshness (see [HANDOFF.md](HANDOFF.md)).

## Local development

From `backend/` (Python 3.12, `uv sync --locked` once):

```powershell
uv run --locked python -m orderfit_mobile.agent.cli
```
Interactive console on the sample order (template mode, no key needed).

```powershell
uv run --locked python -m orderfit_mobile.agent.cli -q "What if my customer pays only 10% advance?"
```
One question; add `--json` for the full response.

```powershell
uv run --locked python -m orderfit_mobile.agent.cli --mode mock --mock-replies orderfit_mobile/agent/samples/mock_replies.json -q "Suppose the buyer is 20 days late while materials get 15% dearer"
```
Simulated AI answers, labelled `mock`.

Live mode (needs your own development key; never commit it):

```powershell
$env:ORDERFIT_MOBILE_AI_MODE="live"; $env:ORDERFIT_MOBILE_AI_BASE_URL="https://api.openai.com/v1"; $env:ORDERFIT_MOBILE_AI_MODEL="<model>"; $env:ORDERFIT_MOBILE_AI_API_KEY="<dev key>"; uv run --locked python -m orderfit_mobile.agent.cli -q "What if payment is delayed by 15 days?"
```

Recorded mode: run live once with `ORDERFIT_MOBILE_AI_CAPTURE_DIR=<folder>`, then use
`ORDERFIT_MOBILE_AI_MODE=recorded` and `ORDERFIT_MOBILE_AI_RECORDINGS_DIR=<folder>`.
Only real captures are accepted; review a capture before committing it.

Use another order with `--snapshot path/to/confirmed_snapshot.json` (the stored confirmed
snapshot payload, same shape as `samples/of01_snapshot.json`).

### Tests

```powershell
uv run --locked pytest tests/agent -q
```

```powershell
uv run --locked pytest -q
```
Whole backend, including the engine regression suite.
