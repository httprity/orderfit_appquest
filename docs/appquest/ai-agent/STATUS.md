# AI agent feature status (2026-11-27)

## Ask OrderFit v2 (2026-12-04)

| Feature | Status |
|---|---|
| `ask_orderfit` and `agent.ask.v2` contract | Implemented and tested; **pending backend route** (Pantha) and **chat screen** (Tayeb) |
| Exact-plan evaluation of the saved terms and the changed terms | Implemented and tested |
| Arbitrary advance (% or amount, with date), payment dates, supplier cost and date, existing v1 what-ifs, combined changes | Implemented and tested |
| English / Bangla / Banglish, Bangla numerals; both prototype questions in all three | Implemented and tested |
| Multi-turn clarification (client-held `pending`), stale and cross-order rejection | Implemented and tested |
| Policy, coverage and missing-cost warnings; no verdict when withheld | Implemented and tested |
| Numeric grounding, no mutation of saved terms, live/template provenance | Implemented and tested (live model simulated) |
| Financing questions | Deferred (refused) |
| Verdicts on real backend data | **Blocked by P-06 M1**: without a records-coverage date every evaluation is withheld |

v1 status below.

Implementation and integration are tracked separately. "Implemented and tested" means
the standalone agent works locally with automated tests; it does **not** mean the app can
use it yet. Test evidence: `uv run --locked pytest tests/agent -q` (126 passed) and the
full backend suite (355 passed, 31 PostgreSQL tests skipped without a disposable database).

| Feature | Status |
|---|---|
| Public entry point `run_what_if` and `agent.whatif.v1` contract | Implemented and tested; pending backend integration |
| What-if understanding: template grammar (11 change kinds, combinations) | Implemented and tested |
| What-if understanding: live AI (OpenAI-compatible provider) | Implemented and tested with simulated HTTP; **pending live-provider verification** (no development key used) |
| Recorded replay and capture (genuine captures only) | Implemented and tested; no genuine capture exists yet (needs one live run) |
| Mock mode (tests and CLI, labelled `mock`) | Implemented and tested |
| Validation: types, ranges, grounding of numbers, conflicts, applicability | Implemented and tested |
| Prompt-injection, action and other-tenant rejection | Implemented and tested (pattern-based; defence in depth, the typed change list is the real boundary) |
| Original snapshot never modified; whitelisted fields only | Implemented and tested |
| Engine as source of truth via `compute_order_evaluation` | Implemented and tested (results equal direct canonical evaluation) |
| Before/after comparison and plain-language explanation | Implemented and tested (figures checked against the response) |
| `short_summary` ≤ 160 ASCII chars (SMS/USSD screen) | Implemented and tested; use by Sazid's SMS/USSD features is a proposal |
| Provenance `live` / `recorded` / `template` (+ `mock` dev only) | Implemented and tested; pending frontend integration (badge) |
| Provider timeouts, rate limits, auth errors, outages, malformed output | Implemented and tested (simulated) |
| Developer CLI | Implemented and tested manually |
| Mobile what-if API route | **Pending backend integration** (Pantha) |
| What-if screen and "AI live" badge | **Pending frontend integration** (Tayeb) |
| Provider key and environment in production | **Pending deployment** (Sazid) |
| BE-09 "Done when" (badge visible from the app) | **Blocked** on the three items above |
| EN-08 result fields | Reused unchanged; closure pending Tayeb's confirmation |
| AI-worded explanations (slot-based, like legacy `explain_slots`) | Proposed future enhancement |
| Instalments, production timing, financing what-ifs | Proposed future enhancement (engine/contract work first) |
| Bangla questions | Proposed future enhancement (template grammar is English; live models may handle Bangla but untested) |

## Known limitations

- Template grammar covers common English phrasings only; anything else asks back.
- "Customer pays N days late" changes the agreed payment days in the base case; the
  downside and severe stresses still add their own delays on top (same as any evaluation).
- An advance is chosen from the engine's evaluated options (0/10/20/25/30/40/50 %); if the
  engine did not list that plan (unsafe or dominated), the response says so.
- Live mode uses one OpenAI-compatible adapter; other providers need a small new adapter
  in `provider.py`.
- A default completed response is about 110 KB because of one 340-point cash series; use
  `series="none"` when the chart is not shown.
