# Ask OrderFit v2 (`agent.ask.v2`)

One what-if question about **one saved order**, answered by the deterministic engine. Advisory
only: the saved order and its terms are never changed, nothing is sent to the customer, and
every figure comes from `engine.evaluate_plan` / `engine.summarize`. v1 (`run_what_if`,
`agent.whatif.v1`) is unchanged and still supported.

Integration (routes, mapping, mobile): [Integration guide](../INTEGRATION-GUIDE.md), section 5.5.

## Entry point

```python
from orderfit_mobile.agent import AskRequest, OrderContext, ask_orderfit

ctx = OrderContext(business_id=..., order_id=..., order_ref="OF-2839",
                   customer_name="Nahar Enterprise", input_version=..., financial_revision=...,
                   engine_input=_to_engine_input(snapshot),  # the backend's own mapper
                   policy=business_policy)                    # or None
response = ask_orderfit(AskRequest.model_validate(body), ctx, settings=AgentSettings())
```

The agent package never imports the backend services (`tests/agent/test_agent_boundaries.py`):
the backend builds `engine_input` exactly as it does for an evaluation, after authorization.

## Modules

| Module | Role |
|---|---|
| `ask.py` | orchestration: freshness, guards, clarification, grammar/model, validation, exact evaluations, answer |
| `ask_contracts.py` | `AskRequest`, `OrderContext`, `Pending`, `AskResponse` |
| `ask_grammar.py` | deterministic reader (template provenance); all refusals are decided here |
| `ask_changes.py` | change kinds, grounding and range validation, applying changes to a copy |
| `ask_answer.py` | English / Bangla answer, warnings, clarifications, refusals, SMS summary |
| `language.py` | language detection, Bangla numerals, canonical English form, lakh formatting |
| `prompts/ask.system.md` | model prompt `ask.mobile.v2` (used only when the grammar cannot read a question) |
| `llm.py` | shared with v1: `propose(..., spec=PromptSpec)` keeps v1 behaviour |

## What a question may change

Advance (percentage up to two decimals, or an amount, with or without a date), advance date,
remaining-payment date, customer delay in days, payment days after the order, supplier cost
(percentage or amount), all order costs (percentage), supplier payment date or delay, safety
reserve, order value, other customers' payment delay. Up to six changes combined, each kind
once. With no date, a new advance is paid on the saved advance date (stated in `notices`).

## Languages

English, Bangla and Banglish questions; Bangla numerals are normalized. Replies are Bangla for
Bangla-script questions and English otherwise, unless `reply_language` asks for `en` or `bn`.
Money uses lakh grouping (৳6,54,500); Bangla replies use Bangla numerals.

## Conversation

No server-side chat storage. A missing value returns `needs_clarification` with `options` and
`pending`; the app sends `pending` back with the reply. A reply that is a full question
replaces the pending one. At most three clarification turns. `pending` is tied to the saved
input hash: if the order changed meanwhile, `STALE_CLARIFICATION`.

## Refused or rejected

| Case | Result |
|---|---|
| Another order, compare orders | `unsupported` / `cross_order` |
| Accept, send, apply, save, cancel | `unsupported` / `action_request` |
| "My records are complete", acknowledge records | `unsupported` / `coverage_statement` (only the cash settings screen can state coverage) |
| Loans, financing | `unsupported` / `financing` (deferred) |
| Installments; production timing, milestones | `unsupported` |
| Instructions aimed at the system | `rejected` / `SUSPICIOUS_INPUT` |
| Outdated app view, wrong order | `rejected` / `STALE_CONTEXT`, `WRONG_ORDER` |
| A figure not written in the question | `rejected` / `UNGROUNDED_VALUE` |

## Verdicts and warnings

The answer gives no Safe / Not safe verdict when the engine withholds one (records not confirmed
far enough, a cost not entered): figures are still shown, with a warning. A qualified verdict
names its conditions (for example the supplier has not confirmed a later date). An advance
above the business policy is reported as outside policy.

## Provenance

`template` (grammar), `live` / `recorded` (a real model), `mock` (tests and CLI only), with
`model_consulted` and `fallback_code`. Any provider failure falls back to the grammar.

## Tests

`tests/agent/test_ask_v2.py` (Nahar order, figures checked by hand, both prototype questions in
all three language styles) and `tests/agent/test_ask_language_grammar.py`.
