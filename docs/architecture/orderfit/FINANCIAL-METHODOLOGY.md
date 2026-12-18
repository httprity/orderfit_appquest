# OrderFit financial methodology and audit

Audit of the production engine `engine-0.2.1` (`backend_legacy/orderfit/engine/`), carried
out on 2026-11-25 at commit `fe5ad46` before EN-08 and before the engine moves into the
new mobile backend (`backend/orderfit_mobile/`). This document describes the current
implementation. It does not change it. Every finding names the code it comes from, and
every external claim names the page it was read from.

Later rules: explicit payment terms, missing versus zero costs, business policy, separated
status and exact-plan evaluation (`engine-0.6.0`) are described in the
[engine-0.6.0 handoff](../../archive/appquest/ENGINE-0.6.0-HANDOFF.md); the exact minimum advance, supplier
adjustments, P-08 and hypothetical financing (`engine-0.7.0`) in the
[engine-0.7.0 handoff](../../archive/appquest/ENGINE-0.7.0-HANDOFF.md); opening-cash semantics,
settlement, event provenance, the business baseline, the baseline forecast, freshness and
cost-overrun exposure (`engine-0.8.0`) in the
[engine-0.8.0 handoff](../../archive/appquest/ENGINE-0.8.0-HANDOFF.md). This audit is not rewritten.

| Status | Meaning in this document |
|---|---|
| **Confirmed** | Read in the code and reproduced by an independent hand calculation (section 5) or an existing passing test |
| **Potential issue** | The code behaves as written, but the behaviour is questionable, inconsistent or easy to misuse |
| **Missing** | Logic a task or the product needs that the engine does not have |

## Audit summary

**Checks run on 2026-11-25** (Windows, Python 3.12.13 via uv):

| Check | Result |
|---|---|
| `backend_legacy`: `pytest -q tests/engine tests/test_architecture.py` | 108 passed |
| `docs/architecture/orderfit/fixtures/reference_engine.py --check` | 22 cases, 0 problems (`ref-0.1.0`) |
| `docs/architecture/orderfit/fixtures/selftest.py` | 0 failures |
| Independent hand-calculated cases H1–H8 (section 5), run against `orderfit.engine` | 32 of 32 checks match |

**Confirmed correct:** integer minor-unit money; one half-up basis-point rounding rule;
daily cash sweep with outflows before inflows; per-day reserve check relative to the
same-scenario baseline; funding gap, shortage days and breach intervals; incremental
profit that excludes non-incremental (already owned) costs; deposit concession and
schedule; supplier extension and surcharge; flat-term loan events and cost; principal
treated as cash, not cost; stress scenarios move only non-confirmed events; deterministic
input hash; the engine imports no AI, network or storage code.

**Potential issues (13)** and **missing logic (6)** are listed in section 7. The four that
matter most before migration:

1. `interest_bps` is a flat rate **per loan term**, not per year (P-01). If a person or
   the AI enters an annual rate, the cost is wrong by the factor `365 / term_days`.
2. Stress scenarios change cash but never profit (P-02). A plan can survive the severe
   scenario on cash while making a loss in it.
3. The mobile app's mock "order fitting" module is a second financial engine in
   TypeScript, with different reserve, advance and lever rules (P-11). It must not
   become the live behaviour. The new backend has to own fitting.
4. `EvaluationResultV1` does not carry the risk level, funding gap, shortage days,
   deposit amount or receipt dates (section 8). Without them the app would have to
   calculate figures itself, which the architecture forbids.

---

## 1. Financial formulas and definitions

Notation: `t` is a calendar day from `as_of` to `H_end`. `R` is the reserve. `B0` is the
opening balance. All amounts are integer minor units (BDT × 100). Code references are in
`backend_legacy/orderfit/engine/`.

### 1.1 Money and rounding

| Item | Definition | Code |
|---|---|---|
| Money | Python `int` minor units; currency exponent 2 for BDT, USD, EUR, GBP; one currency per case | `money.py`, `models.py` |
| Basis-point rounding | `apply_bps(a, b) = (a × b + 5000) // 10000`: round half up, non-negative inputs only. The single rounding rule for fees, interest, discounts, surcharges, deposits, haircuts and overruns | `money.py:10` |
| Exact split | `split_exact(total, n)`: `n` parts of `total // n`, remainder on the last part, so the parts sum exactly | `money.py:17` |
| Decimal boundary | `to_minor` rejects a fractional minor unit. It never rounds input. | `money.py:37` |

### 1.2 Daily cash position

```
outs(t)   = sum of outflows dated t
ins(t)    = sum of inflows dated t
trough(t) = close(t-1) - outs(t)          close(as_of - 1) = B0
close(t)  = trough(t) + ins(t)
```

Within a day, every outflow is applied before any inflow, so `trough(t)` is the lowest
balance the day can reach (`timeline.py:17`). A second implementation, which processes
events one by one (`bruteforce_series`, `timeline.py:110`), cross-checks the sweep in the
reference run and in tests.

### 1.3 Reserve, breach and funding gap

| Metric | Formula | Code |
|---|---|---|
| Lowest balance | `min_t trough(t)`; lowest date = earliest `t` that reaches it | `timeline.py:80` |
| Headroom | `lowest balance - R` (negative means a breach) | `timeline.py:94` |
| First shortfall date | earliest `t` with `trough(t) < R` (absolute) | `timeline.py:83` |
| Required level | `L_S(t) = min(R, trough_baseline_S(t))`: the reserve, or the baseline balance when the baseline is already below it | `timeline.py:86` |
| Order-caused violation | `trough_S(t) < L_S(t)`; strict, so a balance exactly at the level passes | `timeline.py:87` |
| Shortage days | count of violation days (`order_caused_violation_days`) | `timeline.py:97` |
| Maximum funding gap | `max_t (L_S(t) - trough_S(t))⁺`: the smallest single injection at `as_of` that removes every order-caused violation | `timeline.py:89` |
| Absolute gap | `max_t (R - trough_S(t))⁺`, including breaches the baseline already has | `timeline.py:90` |
| Feasible in scenario S | no violation day | `timeline.py:101` |
| Breach intervals | consecutive violation days grouped, each with its worst gap; inherited (baseline) breaches reported separately | `analyse.py:293` |

The funding gap is a peak, not a sum. Because each day's balance already accumulates every
earlier flow, the largest single-day gap is the cash the business must hold or borrow.
Adding the daily gaps would double-count.

### 1.4 Order economics (base scenario)

```
concession_bps  = deposit_discount_bps + (deposit_discount_bps_per_10pct × deposit_pct) // 10   if deposit_pct > 0, else 0
concession      = apply_bps(revenue, concession_bps)
revenue_net     = revenue - concession
surcharge       = Σ apply_bps(cost, ext_surcharge_bps)   over incremental, deferrable costs, when an extension is used
cost_total      = Σ incremental costs
profit_before_financing = revenue_net - cost_total - surcharge
financing_cost  = loan fees + loan interest               (principal excluded)
net_profit      = profit_before_financing - financing_cost
```

Code: `events.py:46`, `events.py:87`, `evaluation.py:22`. Costs with `incremental = false`
are left out of both profit and cash and are listed in `excluded_costs`.

### 1.5 Customer receipts

| Receipt | Date | Amount | Code |
|---|---|---|---|
| Deposit | `order date + deposit_lead_days` | `apply_bps(revenue_net, deposit_pct × 100)` | `events.py:62` |
| Final receipt | `anchor date + terms.days` (anchor: order, invoice or delivery) | `revenue_net - deposit` | `events.py:75` |

Both are created with certainty `expected` (`events.py:120`), so stress scenarios can
move them.

### 1.6 Supplier extension

For each incremental cost with `deferrable = true`, an extension of `ext_days` moves the
payment date by `ext_days` and adds `apply_bps(amount, ext_surcharge_bps)` to it
(`events.py:97`). Non-deferrable costs keep their dates.

### 1.7 Financing (fixed-term loan only)

```
draw date      = max(as_of + lead_days, available_from)        ineligible if draw date > valid_until
repayment date = draw date + term_days
fee            = apply_bps(P, fee_bps) + fee_flat              dated at draw or at repayment (fee_at)
interest       = apply_bps(P, interest_bps)                    flat for the whole term, dated at repayment
events         = draw (in), fee (out), interest (out), repayment of P (out)
```

Code: `financing.py:16`. The principal `P` comes from the offer grid
`min, min + step, …, max`. Loan sizing scans that grid upwards and keeps the smallest
amount that is feasible in the base scenario and in the named scenario, for each of base,
downside and severe (`options.py:30`). No monotonic shape is assumed, because a larger
loan also means a larger repayment on a fixed date.

### 1.8 Stress scenarios

| Field | Effect | Applies to | Code |
|---|---|---|---|
| `order_receipt_delay_days` | moves receipts later | non-confirmed `order_final_receipt` and `order_stage_receipt` events (this order **and baseline events of those kinds**) | `stress.py:24` |
| `deposit_follows_customer_delay` (default true) | moves the deposit by the same delay | non-confirmed `order_deposit` | `stress.py:29` |
| `order_receipt_haircut_bps` | reduces the receipt amount (partial payment) | the same events as the delay, after the move | `stress.py:26` |
| `ar_delay_days` | moves other customers' collections later | non-confirmed `ar_collection` | `stress.py:31` |
| `cost_overrun_bps` | increases order costs | order-scope outflows of kinds supplier, labour, freight, subcontract | `stress.py:33` |
| `dishonours` (added in `engine-0.3.0`, EN-07) | removes or reverses a named receipt and adds owner-entered recoveries and charges; the target is excluded from every other stress; losses are reported separately and profit is unchanged | the named baseline or order receipt, in this scenario only (`known_dishonours` apply in every scenario) | `dishonour.py`; [EN-07-RESEARCH.md](EN-07-RESEARCH.md) |

Confirmed events never move. Financing events are added after stress and are never
stressed. The baseline counterfactual is re-run under the same scenario, so the order is
judged only on the difference it makes.

### 1.9 Resilience, tolerance and ranking

| Item | Definition | Code |
|---|---|---|
| Resilience level | 0 fails base; 1 passes base; 2 passes base and downside; 3 passes all three | `evaluation.py:28` |
| Target | the owner's target scenario sets the level needed (base 1, downside 2, severe 3). Soft: plans below it rank lower and raise `E-FRAGILE-BEST` | `evaluation.py:50`, `analyse.py:196` |
| Delay tolerance | linear scan of customer delay 0…`scan_days`; first failing delay and last safe delay. Never binary search, because feasibility is not monotone in delay | `tolerance.py:12` |
| Minimum deposit | smallest deposit on a 1 % grid that is base-feasible with no other lever | `tolerance.py:62` |
| Hard constraints | base feasible; financing cost ≤ owner cap in every scenario; `net_profit > min_order_profit` (strict) | `rank.py:85` |
| Dominance | a plan is dropped when a strict sub-plan is at least as profitable, as resilient and as high on its lowest day in every scenario | `rank.py:63` |
| Ranking | lexicographic: meets target first, then the owner's priority list, then less borrowing, smaller deposit, shorter extension, then the option id | `rank.py:25` |
| Close call | top two within `close_call_bps` of profit with different dependencies, where the runner-up is better on another priority: `E-CLOSE-CALL` | `analyse.py:210` |

## 2. Authoritative references

Pages read on 2026-11-25. Quotes are short extracts; everything else is a paraphrase. A
reference supports the general principle named in the second column, not OrderFit's
specific parameters.

| Source | Principle it supports | What the page says (paraphrase) | Used for |
|---|---|---|---|
| ACCA, [Cash budgets](https://www.accaglobal.com/gb/en/student/exam-support-resources/fundamentals-exams-study-resources/f2/technical-articles/cash-budgets.html) (F2 technical article) | Direct cash forecast | Receipts minus payments gives net cash flow. Each period's closing balance is the next period's opening balance. Depreciation "is a non-cash item" and is left out. Credit sales are received in later months. An irrecoverable debt "will never be cash flow". | 1.2, 1.5, P-02 |
| ACCA, [Relevant costs](https://www.accaglobal.com/gb/en/student/exam-support-resources/fundamentals-exams-study-resources/f5/technical-articles/relevant-costs.html) (PM technical article) | Incremental decision costs | A cost is relevant only when the decision causes "a change in cash flow". Sunk costs (already spent or contracted) and committed costs are not relevant. Depreciation is not a cash flow. An opportunity cost is "the value of a benefit foregone" and is relevant. | 1.4, EN-06, L-08 |
| ACCA, [Relevant cash flows](https://www.accaglobal.com/gb/en/student/exam-support-resources/foundation-level-study-resources/ffm/ffm-technical-articles/relevant-cash-flows.html) (FFM technical article) | Incremental decision cash flows | "Only cash flows that arise because of the decision" are included. Committed cash flows that "would have arisen anyway" are excluded. The page says nothing about financing or interest. | 1.4, 1.3 counterfactual |
| BDC, [Techniques for better cash flow management](https://www.bdc.ca/en/articles-tools/money-finance/manage-finances/making-most-working-capital) | Deposits, terms, scenarios | Advises asking "for a deposit with the order" on big orders, negotiating supplier payment terms, and making a cash flow budget first. It asks what happens if a big order is cancelled or a client fails while owing money. A line of credit can bridge payables and receivables. The page sets no reserve figure. | 1.5, 1.6, EN-06, EN-07 |
| Xero US, [Cash flow forecasting: a guide for small businesses](https://www.xero.com/us/guides/cash-flow-forecasting/) (vendor guide, published 26 May 2026) | Forecast mechanics and stress | "Starting balance + total inflows - total outflows = closing balance." Date receipts by payment terms. Recommends a rolling 13-week forecast, best/worst/likely scenarios (for example the largest client paying 30 days late), and "conservative estimates". | 1.2, 1.8, L-01 |
| IFRS Foundation, [IAS 7 Statement of Cash Flows](https://www.ifrs.org/issued-standards/list-of-standards/ias-7-statement-of-cash-flows/) | Classification of borrowing | Financing activities change "the size and composition" of equity and borrowings. The page does not name principal repayment; treating it as a financing flow rather than an expense is this audit's inference from that definition. | 1.4, 1.7 |
| Government of Bangladesh, [Negotiable Instruments Act 1881, s.138](https://bdlaws.minlaw.gov.bd/act-46/section-1519.html) | Dishonoured cheques (Bangladesh) | A cheque must be presented within six months of drawing or within its validity. The payee sends written notice within thirty days of the bank's return. The drawer then has thirty days from receiving notice to pay. Civil recovery remains available. | EN-07 |

**Searched but not read:**

- British Business Bank, *How to create a cash flow forecast in 4 steps*: the site
  returned HTTP 403, so it is not cited.
- MoneyHelper, *Interest rates explained*: also HTTP 403.
- FCA Handbook glossary entry for APR: the page rendered without content.
- Investopedia, *flat interest rate*: the fetch was blocked.

No external source is cited for the flat-rate versus annual-rate point in P-01. That point
rests on the arithmetic shown in example H4.

### Established formulas versus OrderFit rules

| Established (general finance practice, supported above) | OrderFit-specific (product decision, section 3) |
|---|---|
| Opening + receipts − payments = closing | Outflows before inflows within a day |
| Receipts dated by payment terms | Receipt = anchor event + calendar days; no business days |
| Only incremental, future cash flows in a decision | Reserve measured relative to the baseline, not absolute |
| Non-cash items excluded | Strict `<` breach rule; minimum profit strict `>` |
| Sunk and committed costs excluded | Concession schedule: flat bps plus bps per 10 points of deposit |
| Borrowing principal is financing, not cost | Flat per-term interest on a single bullet loan |
| Scenario / what-if forecasting | Three named scenarios; resilience levels 0–3; lexicographic ranking |

## 3. OrderFit-specific business rules

| ID | Rule | Code |
|---|---|---|
| R-01 | Same-day outflows precede inflows | `timeline.py:27` |
| R-02 | The order must not push cash below `min(R, baseline)` on any day; pre-existing breaches are reported separately (`E-PRE-EXISTING-BREACH`) | `timeline.py:86`, `analyse.py:98` |
| R-03 | A balance exactly at the required level passes; one minor unit below breaches | `timeline.py:87` |
| R-04 | Base-scenario feasibility is a hard constraint; the target scenario is soft | `rank.py:88`, `analyse.py:112` |
| R-05 | An order must make strictly more than `min_order_profit` (default 0) after its own costs and financing | `rank.py:93` |
| R-06 | Deposit concession grows with the deposit: flat bps plus bps per 10 percentage points | `events.py:52` |
| R-07 | The deposit is calculated on net revenue (after concession) and falls due `deposit_lead_days` after the order date | `events.py:62` |
| R-08 | One final receipt; staged delivery, start deferral and receivable advances are rejected | `models.py:242`, `models.py:282` |
| R-09 | Only fixed-term loans: one draw, one bullet repayment, flat per-term interest | `financing.py:21` |
| R-10 | Financing terms come only from a supplied offer; nothing is defaulted | `financing.py:16` |
| R-11 | Scenarios are user-specified shifts, never probabilities; confirmed events never move | `stress.py:17` |
| R-12 | A different currency on any event is `unsupported_escalate`; no FX is assumed | `validation.py:34` |
| R-13 | An event dated before `as_of` blocks the evaluation (`E-DATE-IN-PAST`) | `validation.py:39` |
| R-14 | A cost matching a baseline `invoice_ref` blocks (`E-DUPLICATE-OBLIGATION`); same amount within 3 days without a reference warns (`W-POSSIBLE-DUPLICATE`) | `validation.py:43`, `diagnostics.py:33` |
| R-15 | An unknown payment-term anchor asks the owner (`needs_input`); it is never guessed | `validation.py:55` |
| R-16 | Horizon covers every possible event under every scenario and strategy, up to 1,095 days; beyond that the result is `analysis_limit`, not a decline | `horizon.py:13` |
| R-17 | Resource ceilings: strategies, output points and work units are bounded before any calculation | `validation.py:77` |
| R-18 | Only `agent/nodes/compute.py` calls the engine; the engine imports no AI, network, storage or Applink code | `tests/test_architecture.py`, `tests/test_applink_scaffold.py` |
| R-19 | AI proposes extracted facts, what-if parameters and wording. Every number in AI-written text must appear in the engine result or the confirmed terms (number guard); rate and fee lines must match the catalogue (terms guard) | `agent/guards/numbers.py`, `agent/guards/terms.py` |

### Determinism and the AI boundary

- `analyse` reads no clock, no environment and no randomness. The same `EngineInput` gives
  the same `Result`, identified by `input_hash = sha256(canonical JSON)` (`analyse.py:318`).
  `evaluated_at` is stamped by the service layer, outside the engine.
- AI output reaches the engine only as typed, validated inputs: extraction proposals that
  a person confirms, or what-if changes (`ModelWhatIfChange`: delay, deposit %, extension,
  financing, overrun) that build an isolated fork snapshot. The fork is re-run through
  `compute`. AI never writes a result field.
- AI-written explanations are filled from engine figures and then checked by the number
  guard, which rejects any figure not in the result, spelled-out numbers and non-ASCII
  digits.
- Gap: see P-12. A live-model what-if value is not checked against the person's
  instruction text.

## 4. Assumptions and limitations

| ID | Limitation | Effect | Source of the gap |
|---|---|---|---|
| L-01 | The baseline is only what the owner enters. Recurring costs after the last entered event are not generated; a coverage warning (`W-BASELINE-COVERAGE`) is raised but does not block | Results can be optimistic when payroll or rent after the data ends is missing | `diagnostics.py:12` |
| L-02 | Calendar days only; no weekends, public holidays, bank or cheque clearing days | Receipts may arrive later in practice than modelled | `models.py:87` |
| L-03 | No tax or VAT on receipts or costs unless entered as events | Net cash can be overstated | 04 doc, scope |
| L-04 | No FX; one currency per case | Import costs in USD cannot be modelled | R-12 |
| L-05 | Constant reserve; no overdraft or credit line headroom | A business with an unused facility looks tighter than it is | `models.py:209` |
| L-06 | No interest earned or charged on balances; no time value of money | Long-horizon comparisons ignore the cost of money | `timeline.py:17` |
| L-07 | Loans: single bullet repayment and flat per-term interest only; no instalments, no APR | Instalment products cannot be compared | R-09 |
| L-08 | No opportunity cost (for example capacity taken from other work) | Profit can be overstated; ACCA treats opportunity cost as relevant | `evaluation.py:22` |
| L-09 | One order at a time; one final receipt | Concurrent orders compete for the same cash only through the baseline | R-08 |
| L-10 | Profit is reported for the base scenario only | See P-02 | `evaluation.py:22` |
| L-11 | Deposit lead time is an owner/default input, not a negotiated date | A late deposit is modelled only through the stress delay | R-07 |

## 5. Worked numerical examples

These cases were calculated by hand first and then run against `orderfit.engine`
(`engine-0.2.1`). All 32 checks matched. Amounts are shown in BDT; the engine works in
paisa.

**Common inputs:** as-of date 1 Dec 2026; opening cash 500,000; reserve 100,000.

| Baseline event | Date | Amount | Certainty |
|---|---|---|---|
| Payroll (out) | 10 Dec | 200,000 | confirmed |
| Other customer collection (in) | 20 Dec | 150,000 | expected |

| Order | Value |
|---|---|
| Revenue | 600,000; order date 1 Dec; delivery 15 Dec; terms: delivery + 30 days, so the receipt falls on 14 Jan |
| Supplier payment (incremental, deferrable) | 350,000 on 5 Dec |
| Labour (incremental) | 50,000 on 12 Dec |
| Existing inventory (not incremental) | 40,000 on 5 Dec |
| Deposit concession | 0 bps flat + 50 bps per 10 points of deposit; deposit lead 7 days |

### H1: accept as offered

| Day | Movement | Trough | Close | Required level `min(R, baseline)` | Gap |
|---|---|---:|---:|---:|---:|
| 1–4 Dec | none | 500,000 | 500,000 | 100,000 | – |
| 5 Dec | − supplier 350,000 (inventory excluded) | 150,000 | 150,000 | 100,000 | – |
| 10 Dec | − payroll 200,000 | −50,000 | −50,000 | 100,000 | 150,000 |
| 12 Dec | − labour 50,000 | −100,000 | −100,000 | 100,000 | 200,000 |
| 20 Dec | + collection 150,000 (after outflows) | −100,000 | 50,000 | 100,000 | 200,000 |
| 21 Dec – 13 Jan | none | 50,000 | 50,000 | 100,000 | 50,000 |
| 14 Jan | + customer 600,000 (after outflows) | 50,000 | 650,000 | 100,000 | 50,000 |

Results:

- Lowest balance −100,000 on 12 Dec; headroom −200,000.
- First shortfall 10 Dec.
- Shortage days: 10 Dec to 14 Jan inclusive, 22 + 14 = **36**.
- Maximum funding gap **200,000**; final balance 650,000.
- Profit: 600,000 − 350,000 − 50,000 = **200,000**. The 40,000 of existing inventory is excluded.
- One breach interval: 10 Dec – 14 Jan, worst gap 200,000.

### H2: 30 % deposit

- Concession: 50 × 30 // 10 = 150 bps, so the concession is 1.5 % × 600,000 = **9,000** and net revenue is **591,000**.
- Deposit: 30 % × 591,000 = 177,300, due 8 Dec. The remaining 413,700 arrives on 14 Jan.
- 12 Dec trough: 500,000 − 350,000 + 177,300 − 200,000 − 50,000 = **77,300**.
- Funding gap **22,700**, so the plan is not feasible.
- Profit: 591,000 − 400,000 = **191,000**.

### H3: minimum deposit

The 12 Dec trough must reach at least 100,000, so the deposit must be at least 200,000.

| Deposit | Concession | Net revenue | Deposit amount | 12 Dec trough | Result |
|---|---|---:|---:|---:|---|
| 33 % | 165 bps | 590,100 | 194,733 | 94,733 | fails |
| 34 % | 170 bps | 589,800 | 200,532 | 100,532 | passes |

The engine's `minimum_deposit_pct` returns **34**.

### H4: term loan

Offer: 250,000; interest 300 bps per term; fee 100 bps + 500 at draw; lead time 2 days;
term 60 days.

- Draw 3 Dec. Fee 2,500 + 500 = **3,000** on 3 Dec.
- Interest 3 % × 250,000 = **7,500**, and repayment of 250,000, both on 1 Feb 2027.
- Financing cost **10,500**; net profit 200,000 − 10,500 = **189,500**.
- Lowest balance on 12 Dec: 500,000 + 250,000 − 3,000 − 350,000 − 200,000 − 50,000 = **147,000**, so the plan is feasible.
- The cost equals 4.2 % of the principal for 60 days. Annualised without compounding,
  that is 4.2 % × 365 / 60 ≈ **25.6 % a year**, which is not what "3 % interest" suggests
  (P-01).

### H5: pre-existing breach

- Opening cash 50,000, below the 100,000 reserve, with the same payroll and collection.
- Order: 30,000 received on 1 Dec; 10,000 cost on 25 Dec.
- The baseline is below the reserve throughout. The order never pushes cash below
  `min(R, baseline)`, so it is **feasible**.
- The baseline breach is reported separately: `inherited_baseline_breaches` is non-empty
  and `E-PRE-EXISTING-BREACH` is raised.

### H6: rounding

| Input | Exact value | Engine result |
|---|---:|---:|
| `apply_bps(1, 5000)` | 0.5 | 1 |
| `apply_bps(3, 5000)` | 1.5 | 2 |
| `apply_bps(1, 4999)` | 0.4999 | 0 |

A concession of 25 bps per 10 points at a 15 % deposit is exactly 37.5 bps. The engine
uses **37** bps: the bps value is truncated before the half-up amount rounding (P-04).

### H7: stress changes cash, not profit

| Scenario | Final balance |
|---|---|
| 20 % haircut on the customer receipt | 500,000 − 350,000 − 200,000 − 50,000 + 150,000 + 480,000 = **530,000** |
| 10 % cost overrun | 500,000 − 385,000 − 200,000 − 55,000 + 150,000 + 600,000 = **610,000** |

Reported net profit stays **200,000** in both (P-02).

### H8: 100 % deposit

The final receipt event is still created, with amount **0** (P-09).

### Existing fixtures

The 22 reference cases in `fixtures/cases/` (OF-01…OF-17, RINA, PX-01, DEMO-ASK,
DEMO-REPLY) and `fixtures/worked_example.md` (anchor case OF-02) remain the regression
baseline. The fixtures README states that their `intent` labels were tuned after review,
so agreement with them is a consistency check. H1–H8 are independent of them.

## 6. Edge cases and test coverage

| Edge case | Engine behaviour | Covered by |
|---|---|---|
| Balance exactly at the reserve | passes | `test_edges.py::test_b02_balance_exactly_on_reserve_passes_with_zero_margin`, `selftest.py` (B-02) |
| Same-day outflow and inflow | outflow first; trough shows the dip | `test_edges.py::test_m10_same_day_outflow_is_applied_before_inflow`, H1 (20 Dec, 14 Jan) |
| Pre-existing baseline breach | order judged against `min(R, baseline)`; escalation | `test_edges.py::test_b01_inherited_breach_is_not_charged_to_the_order`, H5 |
| Non-incremental cost | excluded from cash and profit, listed | H1, reference OF-03 |
| Duplicate obligation | blocks or warns | OF-17 |
| Unknown anchor or missing date | `needs_input` | OF-14, `test_edges.py::test_missing_anchor_none_is_needs_input_not_a_raw_exception` |
| Other currency | `unsupported_escalate` | OF-16 |
| Event before `as_of` | `blocked_data_conflict` | reference engine and `selftest.py` only; **no production engine test found** |
| Half-up rounding and exact splits | as specified | `tests/engine/test_money.py`, H6 |
| Loan not monotone in amount | grid scan, no direction assumed | design case L-06 in the 04 doc; **no dedicated test found** |
| Delay not monotone | linear scan | `selftest.py` (delay-scan checks), `tolerance.py` |
| Offer expires before draw | offer ineligible | code only (`financing.py:36`); **no dedicated test found** |
| Horizon beyond the ceiling | `analysis_limit` | `test_edges.py::test_unconfirmed_baseline_order_receipt_near_ceiling_is_a_typed_limit` |
| 100 % deposit | zero final receipt event | H8 |
| Stress on profit | not modelled | H7 (documents current behaviour) |
| Order cancellation | **not supported** | EN-06 |
| Cheque dishonour | **not supported** | EN-07 |
| Interest entered as an annual rate | silently wrong | none (P-01) |

## 7. Identified issues and recommended corrections

No correction has been made. Each change that alters a financial output needs a new
calculator version and regression evidence (04 doc, "Reference changes and tests").

### Potential issues

| ID | Severity | Finding | Evidence | Recommendation |
|---|---|---|---|---|
| P-01 | High | `interest_bps` is a flat rate for the whole term, not an annual rate. The legacy confirmed-input contract declares `interest_method: "flat_term"` (`contracts/financial.py:137`), but the engine's own `FinancingOffer` has no method field, and the mobile app shows no rate or method at all. A 12 % p.a. rate entered for a 90-day loan costs about 4× too much. *(Corrected 2026-11-25 during migration: the first version of this row said no contract declared the method.)* | `financing.py:40`, H4 | Rename it in the new contract (`term_interest_bps`) or accept `annual_interest_bps` and convert explicitly with a documented day-count rule. Show the cost in currency next to the rate. Never let AI fill it. |
| P-02 | Medium | Stress changes cash only. A haircut or overrun does not change `net_profit`, and the minimum-profit rule is checked on the base scenario only, so "resilience 3" can hide a loss. | `evaluation.py:22`, H7 | Add per-scenario profit as an output, and decide whether the profit floor applies to the target scenario. This changes outputs, so it needs a new calculator version. |
| P-03 | Medium | "Customer pays late" and "partial payment" also move and cut other non-confirmed `order_final_receipt` events in the baseline, not only this order's. | `stress.py:24`, probe on 2026-11-25 | Decide whether this is intended. If not, limit the delay and haircut to `scope == "order"` and keep `ar_delay_days` for other customers. |
| P-04 | Low | The concession bps value is truncated (`// 10`), which differs from the single half-up rule. | `events.py:55`, H6 | Document it, or compute `apply_bps` on the exact product. Changes outputs on odd grids. |
| P-05 | Medium | `ScenarioSummary.first_breach_date` = order-caused violation **or** absolute shortfall. A feasible order with an inherited baseline breach shows a breach date. | `services/evaluations.py:36`, H5 | In the new contract, expose `first_order_caused_breach_date` and `first_reserve_shortfall_date` separately. |
| P-06 | High (real use) | Baseline coverage is a warning only. Obligations after the last entered event are treated as zero. | `diagnostics.py:12` | Block, or require acknowledgement, when coverage ends before the last possible receipt; show `coverage_through` prominently. |
| P-07 | Low | Order receipts are always `expected`; the ternary on `events.py:120` returns the same value on both branches. A receipt backed by a letter of credit cannot be marked confirmed. | `events.py:120` | Remove the dead branch; add a confirmed-receipt input only if the product needs it. |
| P-08 | Low | The cost overrun is applied to the extended amount including the supplier surcharge (overrun on surcharge). | `events.py:99`, `stress.py:33` | Decide and document; the effect is second-order. |
| P-09 | Low | A 100 % deposit leaves a zero-value receipt event. It is filtered from commitments but appears in `events`. | H8, `compute.py:207` | Skip zero-amount events when building the schedule. |
| P-10 | Low | The code default for `deposit_lead_days` is 7 (`sp.get(..., 7)`), but the model requires the field, so the default never applies; the mobile mock uses "Day 1". | `events.py:71`, `mobile/src/lib/mock/order-fitting.ts:25` | Keep the field required; align the mock or remove it (P-11). |
| P-11 | High (migration) | `mobile/src/lib/mock/order-fitting.ts` (667 lines) is a second engine in TypeScript. It uses an absolute reserve rule (not baseline-relative), splits the advance on gross order value (no concession), puts the advance on "Day 1", and adds levers the engine does not have (collect receivables early, defer supplier, stage production, work milestones). It runs only in mock mode (`orderFittingAvailable = isMock`). | `hooks.ts:385`, `order-fitting.ts:1` | Treat it as a prototype spec. Implement fitting server-side through the engine in `backend/orderfit_mobile/`, with a contract, before any live use, then delete the TypeScript engine. |
| P-12 | Medium | A live-model what-if value (for example `customer_delay_days: 30`) is validated for type and range but not checked against the person's instruction text. No such check was found. | `agent/llm.py:96` | Require each proposed integer to appear in the instruction, or show the parsed change for confirmation before the fork runs (the fork view already shows `changes`). |
| P-13 | Low | `SensitivityResult.profit_minor` is always `null`. | `services/evaluations.py:156` | Fill it from the engine run or remove the field. |

### Missing logic

| ID | Needed for | What is missing | Inputs it needs (none may be guessed) |
|---|---|---|---|
| M-01 | EN-06 | **Order cancellation scenario.** Drop the order's future receipts from a cancellation date; keep costs already paid or committed (ACCA: committed costs cannot be avoided); drop avoidable later costs. | cancellation date; per-cost `committed` or cancellable flag; deposit refund rule (kept, refunded, part refunded); any cancellation fee owed by the customer, as an expected receipt |
| M-02 | EN-07 | **Cheque-dishonour scenario.** Remove or delay a named receipt and add charges. For Bangladesh, s.138 allows thirty days for notice and thirty days after notice for payment, so recovery is realistically later than the original date, but by an amount the owner must state. | the named receipt (`invoice_ref` or event id); dishonour date; recovery date or no recovery; recovered share (bps); bank or return charges as an explicit outflow |
| M-03 | EN-08 | Risk level in the result contract | see section 8 |
| M-04 | EN-08 | Funding gap, shortage days, deposit amount and dates in the result contract | see section 8 |
| M-05 | P-02 | Per-scenario profit | output only |
| M-06 | FE-11 / BE-10 | Link recorded payments and cheque status to baseline events, so a dishonour updates the forecast | BE-10 contract |

## 8. Mapping to `EvaluationResultV1` (input to EN-08)

The current mapping is `backend_legacy/orderfit/services/evaluations.py`. The contract is
`backend_legacy/orderfit/contracts/workflow.py:189`. The app reads it through
`mobile/src/lib/api/generated-api.d.ts:93`.

### 8.1 What is already mapped

| Engine output | `EvaluationResultV1` field | Notes |
|---|---|---|
| `Result.decision` (3 numeric values) | `decision` | `needs_input`, `unsupported_escalate`, `blocked_data_conflict` and `analysis_limit` are rejected by the mapper and need a separate blocked result |
| `Result.recommended` | `recommended_option_key` | null on decline |
| `Result.calculator_version`, `input_hash` | `calculator_version`, `reference_input_hash` | |
| decline candidate, per scenario | `baseline[]` (`ScenarioSummary`) | |
| `accept_as_is` candidate | `as_is` (`OptionResult`) | |
| ranked candidates | `ranked_candidates[]`, `rank` | |
| `Candidate.net_profit` | `base_incremental_profit_minor` | base scenario only |
| `Candidate.financing_cost` | `financing_cost_minor` | |
| `Strategy.loan_minor` | `borrowed_minor`, `parameters.draw_minor` | |
| best ranked profit − candidate profit | `profit_given_up_minor` | floored at 0 |
| `ScenarioMetrics.lowest_balance` | `scenarios[].lowest_balance_minor` | |
| `ScenarioMetrics.headroom` | `scenarios[].lowest_headroom_minor` | absolute: lowest − R |
| violation or shortfall date | `scenarios[].first_breach_date` | conflated (P-05) |
| `order_caused_breaches` | `scenarios[].breaches[]` | `worst_headroom_minor = −max_gap` |
| `inherited_baseline_breaches` | `scenarios[].inherited_baseline_breaches[]` | |
| `feasible` | `scenarios[].hard_feasible` | |
| `resilience ≥ target` | `meets_target` | per option and per scenario |
| `Tolerance` | `tolerance` | |
| strategy levers | `parameters` (deposit %, extension, eligible costs, offer) | |
| escalation codes | `reason_codes`, `alerts` | |
| sensitivity runs | `sensitivity[]` | `profit_minor` always null (P-13) |
| daily series | `Series` endpoint (`SeriesPoint`) | separate call |

### 8.2 Gaps the app would otherwise have to calculate

EN-08 asks for risk level, cash timeline, reserve shortfall and counter-terms. The app is
not allowed to do financial arithmetic, so each of these must arrive ready to display.

| App needs | Engine already has | In the contract today | Proposal for the new contract |
|---|---|---|---|
| Risk level | `Candidate.resilience` (0–3) and the target level | No; only per-scenario booleans | `resilience_level` (0–3) and `target_level` on `OptionResult`. Any wording ("safe in all three scenarios") comes from these two values, not from app logic |
| Cash timeline | `Candidate.series` | Yes, via `Series` | keep |
| Reserve shortfall: how much | `max_funding_gap` | No | `max_funding_gap_minor` on `ScenarioSummary` |
| Reserve shortfall: how long | `order_caused_violation_days` | No (only intervals) | `shortage_days` on `ScenarioSummary` |
| Absolute shortfall | `absolute_gap_vs_reserve`, `first_shortfall_date` | Merged | `absolute_gap_minor`, `first_reserve_shortfall_date`; `first_order_caused_breach_date` separately (P-05) |
| Deposit amount and date | receipt schedule events | No; only `deposit_pct` | `cash_terms[]`: dated, signed amounts from `dated_commitment_events` (deposit, final receipt, extended supplier dates, loan draw, fee, interest, repayment). No arithmetic in the mapper |
| Concession and surcharge | `Candidate.concession`, `surcharge`, `revenue_net`, `profit_before_financing` | No | `concession_minor`, `surcharge_minor`, `net_revenue_minor`, `profit_before_financing_minor` |
| Minimum deposit that fixes the order | `minimum_deposit_pct` (diagnostics only) | No | `minimum_deposit_pct` on the evaluation, null when no deposit alone works |
| Final balance, lowest date | `final_balance`, `lowest_date` | No | `final_balance_minor`, `lowest_balance_date` on `ScenarioSummary` |

All proposed fields are copies of engine values; none requires new financial logic, so
none changes `engine-0.2.1` outputs. Field names are a proposal for Tayeb and Pantha to
agree. The contract files are shared and change only in a PR reviewed by both sides
(`TEAM_ASSIGNMENT.md`).

## 9. Compatibility with the new mobile backend

The engine moves to `backend/orderfit_mobile/engine/` (owner: Samprity). The new service
uses Python 3.12, FastAPI, Pydantic v2, SQLAlchemy Core and manual Alembic migrations
(`backend/AGENTS.md`).

| Topic | Current state | Requirement for the port |
|---|---|---|
| Dependencies | Engine needs only the standard library and Pydantic v2 | Pydantic arrives in `backend/pyproject.toml` only through FastAPI and pydantic-settings; declare `pydantic>=2,<3` explicitly |
| Package | `orderfit.engine` | `orderfit_mobile.engine`, same module layout; keep `ENGINE_VERSION = "engine-0.2.1"` only if outputs are byte-identical |
| Purity | `tests/test_architecture.py` forbids imports of agent, API, store, config, network and AI libraries | Port that test; also forbid `orderfit_mobile.applink` (`TEAM_ASSIGNMENT.md`) |
| Boundary | `agent/nodes/compute.py` maps `ConfirmedInputV1` → `EngineInput` | The new backend has no `contracts/` yet. The confirmed-input contract is needed before a compute boundary can exist; it is Pantha's area and a shared contract |
| Evidence of equivalence | 108 legacy engine tests; 22 reference cases | Port `tests/engine/` to `backend/tests/engine/`, run `reference_engine.py --check` against the new package, and re-run H1–H8 |
| Wire money | integer minor units as decimal strings | unchanged; the app never converts |
| Mock fitting engine | TypeScript, mock mode only | replace with a server endpoint backed by the engine (P-11) |

### Order of work this audit suggests

1. Agree the EN-08 field additions in section 8.2 (contract only, no engine change).
2. Port the engine unchanged into `backend/orderfit_mobile/engine/` with its tests, the
   architecture test and the reference check, as `engine-0.2.1`.
3. Decide P-01, P-02 and P-03 with the team. Any change becomes `engine-0.3.0`, with new
   reference cases and without regenerating old expected outputs.
4. Build EN-06 and EN-07 on the ported engine, with the inputs listed in M-01 and M-02.
