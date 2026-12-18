# EN-06 research: order-cancellation scenario

**Status:** U1–U11 approved on 2026-11-26 with refinements to U4, U8 and U9 (section 12).
Implemented at engine level in `engine-0.4.0` (section 12). The original research predates
end-to-end integration; consult the [integration guide](../../appquest/INTEGRATION-GUIDE.md)
for current status.
**Author:** Samprity (Financial Engine & AI), 2026-11-26.
**Task:** EN-06: "Engine scenario drops the order's future receipts and keeps committed
costs; independent test plus reference case" (`docs/appquest/tasks.json`).
**Reference:** [FINANCIAL-METHODOLOGY.md](FINANCIAL-METHODOLOGY.md),
[EN-07-RESEARCH.md](EN-07-RESEARCH.md) (same method), engine `engine-0.3.0` in
`backend/orderfit_mobile/engine/`.

Each statement is labelled with one of three tags:

| Label | Meaning |
|---|---|
| **[S]** | Stated in a source listed in section 1. The paragraph or section is given. |
| **[A]** | Established accounting or costing practice, from the sources in section 1 |
| **[P]** | OrderFit product decision, proposed here. **Not** an accounting or legal fact. |

No refund percentage, cancellation charge, penalty, salvage value or recovery amount is
assumed anywhere. Each one is an explicit, dated input entered by the owner. The amounts in
the reference cases (section 7) are synthetic test inputs, like the 500 charge in EN-07.

---

## 1. Verified principles and citations

Sources read on 2026-11-26. Quotations are short fragments; the rest is paraphrase.

### 1.1 ACCA: relevant costing

Source: ACCA, *Relevant costs*, PM (F5) technical article,
[accaglobal.com](https://www.accaglobal.com/gb/en/student/exam-support-resources/fundamentals-exams-study-resources/f5/technical-articles/relevant-costs.html).

| # | Principle | Where |
|---|---|---|
| R1 | A cost or revenue is relevant to a decision only if the decision **changes a future cash flow**. The article suggests testing against cash in the bank statement. | Introduction |
| R2 | **Sunk costs** (money already spent) are not relevant. | Heading 1 |
| R3 | **Committed costs** are future costs that cannot be avoided because of an earlier decision (example: a two-year lease). They are not relevant to the new decision. | Heading 1 |
| R4 | Depreciation and book values are not cash flows and are not relevant. | Heading 3 |
| R5 | Increases or decreases in cash flows caused by the decision are relevant, including extra fixed costs the decision creates. Re-apportioned existing fixed costs are not. | Headings 2 and 4 |
| R6 | Revenue given up because of a decision (opportunity cost) is relevant. | Heading 5 |
| R7 | Material already held with no other use is valued at what it could be **sold for** (lost sale proceeds), not its original cost, which is sunk. Material in regular use is valued at current replacement price. | Example 1 (Materials B and C) |

The article does not use the words "avoidable" or "unavoidable". In this document an
**avoidable cost** is a future cash outflow that stops if the order is cancelled; it is the
complement of R2 + R3. That wording is ours **[A, by R1–R3]**.

### 1.2 IFRS 15: advances, refunds and upfront fees

Sources: IFRS Foundation, [IFRS 15 (2026 HTML)](https://www.ifrs.org/content/dam/ifrs/publications/html-standards/english/2026/issued/ifrs15.html);
paragraph 55 and B48–B51 were read verbatim only in the AASB compiled copy,
[AASB 15 (Dec 2022)](https://standards.aasb.gov.au/aasb-15-dec-2022), which states the same
paragraph numbering as IFRS 15.

| # | Principle | Where |
|---|---|---|
| F1 | Consideration received while the contract does not meet the criteria of para 9 is recognised as revenue only when no obligations remain and it is non-refundable, **or** the contract has been terminated and the consideration received is non-refundable. | IFRS 15.15 |
| F2 | Until then it is a **liability**, measured at the amount received. It may represent an obligation to transfer goods **or to refund** the consideration. | IFRS 15.16 |
| F3 | A **refund liability** is recognised when consideration is received and the entity expects to refund some or all of it; it is measured at the amount the entity does not expect to keep, and is updated each period. | IFRS 15.55 (AASB 15 copy) |
| F4 | A contract modification is an approved change in scope or price. Removing remaining goods can be accounted for as a termination of the old contract plus a new contract, when the remaining goods are distinct. | IFRS 15.18–21 |
| F5 | A non-refundable upfront fee often relates to no transferred good and is an advance payment for future goods. | IFRS 15.B48–B49 (AASB 15 copy) |
| F6 | A payment received before transfer is presented as a contract liability. | IFRS 15.106 (summary only, not read verbatim) |

### 1.3 IAS 37: committed and unavoidable costs

Source: IFRS Foundation, [IAS 37 (2026 HTML)](https://www.ifrs.org/content/dam/ifrs/publications/html-standards/english/2026/issued/ias37.html).

| # | Principle | Where |
|---|---|---|
| P1 | A **legal obligation** comes from a contract (explicit or implicit terms), legislation or other operation of law. | IAS 37.10 |
| P2 | An **onerous contract** is one where the unavoidable costs of meeting its obligations exceed the economic benefits expected under it. | IAS 37.10 |
| P3 | Contracts that can be cancelled **without paying compensation** to the other party create no obligation. | IAS 37.67 |
| P4 | Unavoidable costs are the least net cost of exiting: the lower of the cost of fulfilling the contract and any compensation or penalties for failing to fulfil it. | IAS 37.68 |
| P5 | The cost of fulfilling comprises costs that relate directly to the contract: incremental costs (for example direct labour and materials) and an allocation of other directly related costs. | IAS 37.68A |
| P6 | Impairment on assets used in fulfilling the contract is recognised before any onerous-contract provision. | IAS 37.69 |

**[A]** P3 and P4 give the cash meaning of a supplier contract after cancellation: the
business pays either the remaining contract cost or the cancellation compensation, and a
contract cancellable without compensation leaves nothing to pay. Which applies is a fact of
the supplier contract, not something the engine can derive.

### 1.4 IAS 2: inventory left after cancellation

Source: IFRS Foundation, [IAS 2 (2026 HTML)](https://www.ifrs.org/content/dam/ifrs/publications/html-standards/english/2026/issued/ias2.html).

| # | Principle | Where |
|---|---|---|
| N1 | **Net realisable value** is the estimated selling price in the ordinary course of business less estimated costs of completion and costs necessary to make the sale. | IAS 2.6 |
| N2 | Inventories are measured at the lower of cost and NRV. | IAS 2.9 |
| N3 | NRV estimates use the most reliable evidence available when they are made. | IAS 2.30 |
| N4 | NRV of inventory held for a firm sales contract is based on the **contract price**. Quantities above firm contracts use general selling prices. | IAS 2.31 |
| N5 | A write-down to NRV and any inventory loss is an expense in the period it occurs. | IAS 2.34 |

**[A]** By N4, once the order is cancelled the goods bought for it no longer have the
contract price as their NRV. What they will sell for is a new estimate (N1, N3) and, for
cash purposes, a future receipt only when a buyer and date exist (R1, R7).

### 1.5 Bangladesh: Contract Act, 1872

Source: [Contract Act, 1872 (Act IX of 1872), print view, bdlaws](https://bdlaws.minlaw.gov.bd/act-print-26.html).

| # | Rule | Where |
|---|---|---|
| L1 | If a party refuses to perform, or disables itself from performing, its promise entirely, the promisee may end the contract, unless it has signified acquiescence in its continuance. | s.39 |
| L2 | On rescission of a voidable contract, the rescinding party restores any benefit received, so far as may be. | s.64 |
| L3 | A person who received an advantage under a void agreement, or one that becomes void, must restore it or compensate for it. Illustration (d): an advance must be refunded, with no claim for lost profit. | s.65 |
| L4 | Compensation for breach covers loss that arose naturally in the usual course of things, or that the parties knew was likely. Remote and indirect loss is excluded. The means of remedying the inconvenience must be taken into account. | s.73 and Explanation |
| L5 | Where the contract names a sum (or a penalty) payable on breach, the injured party may receive reasonable compensation **not exceeding** that sum, whether or not actual loss is proved. | s.74 |
| L6 | A party who rightly rescinds a contract is entitled to compensation for damage from its non-fulfilment. | s.75 |

**[P]** These sections say that a refund, retention, compensation or penalty **depends on the
contract and the facts**. A named sum is a ceiling, not an amount owed (L5). The Act gives
no percentage and no timetable that the engine could apply. So the engine takes every such
amount and date as an owner input and never derives one from the Act.

### 1.6 Searched but not verified

- IFRS 15.55 and B48–B51 could not be read in the 2026 IFRS HTML (page split). They were
  read in the AASB 15 compiled copy dated December 2022; wording may differ slightly from
  the 2026 edition.
- ICAB's copies of IFRS 15 and IAS 2 (icab.org.bd PDFs) returned unreadable binary.
- IFRS 15.106–107 were seen only in a tool summary (F6 is marked accordingly).
- No source was found for a customary Bangladesh refund percentage, cancellation charge or
  forfeiture rule for SME trade orders. None is assumed.
- The Sale of Goods Act, 1930 was not read. Nothing below relies on it.

---

## 2. Research findings (questions 1–8)

### 2.1 What a cancellation does to future receipts and expenses

**[A]** By R1–R3, the cash consequence of a cancellation is the set of **future** cash flows
that change. Applied to one order:

| Cash flow of the order | After cancellation on date C | Basis |
|---|---|---|
| Customer receipts due on or after C | Stop, unless the customer still owes for goods already delivered (partial cancellation) | R1; F4 |
| Customer receipts already received before C (a deposit) | Already in cash. Kept, refunded in part, or refunded in full, as the contract and facts say | F1–F3; L3, L5 |
| Costs already paid before C | Sunk. Stay in history, no new cash effect | R2 |
| Costs due on or after C that cannot be avoided | Committed. Still paid as scheduled | R3; P1 |
| Costs due on or after C that stop | Avoidable. Removed | R1 |
| Supplier cancellation charge | New outflow, when the supplier contract provides for one | P3, P4; L5 |
| Compensation from the customer | New inflow, when agreed or awarded | L4–L6 |
| Sale of goods bought for the order | New inflow, only with a buyer, amount and date | N1, N3, N4; R7 |
| Financing drawn for the order | Unchanged. Repayments and interest stay due | P1 (loan contract) |

### 2.2 Preserving history without double counting

**[P]** The engine already separates history from future: the opening balance on `as_of`
contains everything paid or received before it, and every event is dated on or after
`as_of` (`E-DATE-IN-PAST`). A cancellation therefore never re-adds or reverses anything in
the opening balance. It changes only events dated on or after `as_of`, and among those:

- events dated **before** C have happened under the contract and are kept;
- events dated **on or after** C are removed, kept or replaced according to explicit
  dispositions (section 4).

Three double-counting risks need rules (all **[P]**):

| Risk | Example | Rule |
|---|---|---|
| A refund, charge, compensation or sale is entered twice | BE-10 imports the refund as an `other` outflow and the cancellation also lists it | Each cancellation flow may carry a `ref`; a baseline event with the same `invoice_ref` is rejected (`E-DUPLICATE-CANCELLATION-FLOW`), as EN-07 does for recoveries |
| An accepted order's obligations are deleted **and** a recorded cancellation is passed | The backend removes the receivable and the engine removes it again | One source only: either the backend keeps the obligations and sends the cancellation, or it does not send one. Targets that do not exist are rejected, not ignored (`E-CANCELLATION-TARGET`) |
| One order cancelled twice | Recorded and what-if on the same accepted order | Each target is cancelled at most once per scenario (`E-DUPLICATE-CANCELLATION`) |

### 2.3 Already-paid, committed and avoidable costs

**[A]** Paid = sunk (R2); committed = unavoidable future (R3, P1, P4); avoidable = stops (R1).
**[P]** The engine cannot tell committed from avoidable: that depends on the supplier
contract, the stage of work and any negotiation (P3, P4). So every order cost dated on or
after C needs an owner disposition:

| Disposition | Allowed when | Cash effect |
|---|---|---|
| `paid` | cost dated before C | none (already in the series as scheduled) |
| `committed` | cost dated on or after C | kept on its date and amount |
| `avoided` | cost dated on or after C | removed |
| `avoided` + a `supplier_cancellation_charge` flow | cost dated on or after C | cost removed, charge added on its own date |

Costs dated before C need no entry (they default to `paid`); an explicit `avoided` on one is a
data conflict (`E-CANCELLATION-AVOIDED-PAST`). A future cost without a disposition is
decision **U2**.

`existing_inventory` costs with `incremental: false` are already excluded from the order's
cash (`events.cost_events`), so they need no disposition.

### 2.4 Full, partial and non-refundable customer advances

**[A]** A deposit received before cancellation is cash already held. Whether the business
keeps it depends on the contract and facts: a liability to refund (F2, F3), restoration of an
advantage (L3), or retention as compensation capped by any named sum (L5). Accounting
treatment is not the engine's concern; its cash effect is a refund outflow or nothing.

**[P]** The owner states the outcome explicitly:

| `advance_outcome` | Meaning | Engine effect |
|---|---|---|
| `retained` | Nothing is refunded | No new event |
| `refunded` | One or more refunds, each dated, in **bps of the advance received** | `cancellation_refund` outflows |

Refunds are in bps for an order-scope cancellation, because the deposit differs per plan
(same reason as EN-07 U2). For a baseline-scope cancellation (an accepted order already in
the baseline) refunds are absolute amounts. Total refunds must not exceed the advance
(`E-CANCELLATION-REFUND-EXCEEDS`). A refund when no advance was received in that plan makes
the refund part not applicable for that plan, and it is reported, not silently dropped.

### 2.5 Interaction with cheque dishonour and existing stresses

**[P]** Order of operations inside `stress.apply_scenario_with_effects`, for each scenario:

1. **Cancellation** (new): remove, keep or replace order or baseline events by the rules
   above, using each event's **scheduled** date (before any stress moves it).
2. **Existing stresses**, unchanged in meaning: delay, haircut, AR delay, cost overrun.
   Removed events no longer exist. New cancellation flows are of new kinds that no stress
   moves. Whether kept receipts and committed costs remain exposed to delay, haircut and
   overrun is decision **U6**.
3. **Dishonours** (EN-07), unchanged. A dishonour whose target was removed by the
   cancellation is reported `applicable: false`, as today for a missing target.

| Interaction | Rule [P] |
|---|---|
| Deposit cheque dishonoured, and the order cancelled after it | A refund of an advance that was never cleared would pay out money not received. Rejected (`E-CANCELLATION-REFUND-DISHONOURED`), decision **U9** |
| Final receipt dishonoured, order cancelled before its date | The receipt is removed by the cancellation, so the dishonour is not applicable |
| Order receipt delay pushes a receipt dated before C past C | The receipt was due before C and stays (cancellation uses the scheduled date) |
| Cost overrun on a removed cost | Nothing to overrun |

### 2.6 Effect on the cash timeline and the existing metrics

No new metric is needed. The existing series and metrics already measure what changes:

| Metric | How cancellation shows up |
|---|---|
| Daily trough and close | Lost receipts, refunds and charges lower later balances. Avoided costs and salvage raise them |
| Lowest balance, headroom | Usually move when the lost receipt was the order's main inflow (case C4) |
| Shortage days, `order_caused_violation_days` | Days below `min(R, baseline trough)` (unchanged rule, 2.7) |
| `max_funding_gap` | Largest gap on those days |
| `final_balance` | Planned final balance plus the cancellation's cash effect |
| Profit (`net_profit`) | **Unchanged** (decision **U3**); cancellation money is reported separately |

**[A]** As in EN-07 (section 2.5 there), a day's shortfall, money still held in unsold goods,
and a permanent loss are different things. **[P]** The engine reports the cancelled order's
own net cash and the parts that make it up (section 6), and never labels any of it a
permanent loss: goods may still be sold, and claims may still be settled, after the horizon.

### 2.7 Baseline-relative reserve

**Current rule** (methodology R-02): the order fails on day t if
`trough_candidate(t) < min(R, trough_baseline(t))`, both built under the same scenario.

**[P]** No change to the rule. It only needs one clarification, which follows EN-07 2.7:

| What is cancelled | Baseline series | Candidate series | Effect on the new order's feasibility |
|---|---|---|---|
| The order under evaluation (order scope, what-if only) | unchanged (no order events) | changed | Whole effect is order-caused (cases C1–C4) |
| A previously accepted order in the baseline (baseline scope) | changed | changed | The new order is **not blamed** for the change (case C5) |

A baseline-scope cancellation can raise the baseline trough (avoided costs larger than lost
receipts). The floor is still capped at R, so this never makes the reserve test stricter
than R.

### 2.8 Recorded and what-if cancellations

**[P]** Same split as EN-07 U1:

| Kind | Where | Scope allowed | Applies in |
|---|---|---|---|
| Recorded (a fact) | `EngineInput.known_cancellations` | `baseline` only. The order under evaluation has not been accepted, so it cannot have been cancelled | every scenario and every delay scan |
| What-if | `Stress.cancellations` | `order` or `baseline` | its own scenario only |

A recorded cancellation may have C before `as_of` (it happened already). It still changes
only events dated on or after `as_of`.

---

## 3. How it maps onto the current engine

Engine facts from `backend/orderfit_mobile/engine/` at `engine-0.3.0`:

| Engine part | Today | What EN-06 needs |
|---|---|---|
| `models.EventInput.kind` | 20 fixed input kinds | Unchanged. Generated kinds `cancellation_refund` (out), `cancellation_charge` (out), `cancellation_compensation` (in), `salvage_proceeds` (in), like EN-07's `cheque_*` kinds. Owners cannot enter them as ordinary events |
| `models.Stress` | delays, overrun, haircut, `dishonours` | Add `cancellations` (normalised to `None` when empty, like `dishonours`) |
| `models.EngineInput` | `known_dishonours` | Add `known_cancellations` (normalised to `None`) |
| `events.build_events` | baseline + order → `apply_scenario_with_effects` → + financing | Unchanged order. Financing events are added after the scenario step, so a loan stays due |
| `stress.apply_scenario_with_effects` | target exclusion, shifts, overrun, then dishonours | Cancellation first (2.5); then the existing steps |
| `timeline.scenario_metrics` | recomputes the baseline through `apply_scenario` with dishonours | Same call also passes cancellations, so a baseline-scope cancellation changes the counterfactual |
| `horizon.horizon_end` | covers all input and dishonour dates | Add cancellation flow dates. Removed events stay in the horizon calculation (it is computed from inputs), so the horizon never shrinks |
| `validation.validate_case` | dates, duplicates, dishonour rules | Add the rules in section 8 |
| `tolerance` delay scan | builds its own scenario dicts; recorded dishonours still apply because `scenario_dishonours` reads them from the case | Read `known_cancellations` from the case the same way, so no change in `tolerance.py` |
| `evaluation.py` profit | base-scenario profit | No change (U3) |
| `ScenarioMetrics` | `dishonours` | Add `cancellations: list[CancellationEffect] | None`, `null` without cancellations |

There is still one engine. The cancellation is a transformation of the event list inside the
scenario step that already feeds both series, exactly where EN-07's dishonour sits.

---

## 4. Proposed engine-local input model [P]

```python
class CostDisposition(Frozen):
    cost_id: str                     # order cost id, or baseline event id for baseline scope
    status: Literal["committed", "avoided"]

class CancellationFlow(Frozen):      # owner-entered, never generated or defaulted
    kind: Literal["advance_refund", "customer_compensation",
                  "supplier_cancellation_charge", "salvage_proceeds"]
    date: Date
    amount: Positive | None = None                       # absolute
    bps_of_advance: Annotated[int, Field(ge=1, le=10000)] | None = None  # order-scope refunds only
    certainty: Certainty
    ref: str | None = None           # duplicate check against baseline invoice_ref

class Cancellation(Frozen):
    id: str
    target_scope: Literal["order", "baseline"]
    cancellation_date: Date          # C: the date the cancellation takes effect
    baseline_event_ids: list[str] | None = None   # baseline scope: the accepted order's events
    kept_receipt_bps: Annotated[int, Field(ge=0, le=10000)]  # 0 = full cancellation (U5)
    advance_outcome: Literal["none", "retained", "refunded"]
    cost_dispositions: list[CostDisposition] = []
    flows: list[CancellationFlow] = []
    reason: Literal["customer_cancelled", "business_cancelled", "mutual"] | None = None  # information only
    unrecovered_spend: Literal["open", "written_off"]   # owner-declared; section 12
```

Model-level checks: exactly one of `amount` / `bps_of_advance`; `bps_of_advance` only for
`advance_refund` on an order-scope cancellation; refunds present iff
`advance_outcome == "refunded"`; `baseline_event_ids` present iff scope is `baseline`;
order scope only in `Stress.cancellations`.

---

## 5. Formulas and event transformations [P]

Let C be the cancellation date, T the set of target events (order scope: all `scope == "order"`
events of the candidate; baseline scope: the listed baseline ids).

**Receipts** (inflows in T):

- scheduled date < C: kept.
- scheduled date ≥ C: removed. If it is `order_receipt_1` and `kept_receipt_bps = k > 0`, it is
  replaced by `apply_bps(A, k)` on its original date (the delivered part still owed).

**Advance** (the `order_deposit`, or for baseline scope the listed inflows dated before C):

- `advance_received` = its amount if dated before C, else 0.
- refund amounts: `apply_bps(advance_received, b_i)`; when the bps sum to 10,000 the last
  takes the exact remainder (EN-07 `recovery_amounts` rule). Absolute amounts for baseline
  scope.
- `advance_retained = advance_received − Σ refunds`.

**Costs** (outflows in T):

- scheduled date < C: kept (paid).
- scheduled date ≥ C: `committed` → kept; `avoided` → removed.

**New flows:** each `CancellationFlow` becomes one event of its generated kind, dated as
entered, scope = target scope, certainty as entered.

**Reported totals** for one cancellation, one plan, one scenario:

| Field | Formula |
|---|---|
| `receipts_removed` | Σ scheduled receipts dated ≥ C (full amount) |
| `receipts_kept_partial` | `apply_bps(A_final, k)` when k > 0, else 0 |
| `advance_received`, `advance_refunded`, `advance_retained` | as above |
| `costs_paid` | Σ target costs dated < C |
| `costs_committed` | Σ costs with disposition `committed` |
| `costs_avoided` | Σ costs with disposition `avoided` |
| `supplier_charges`, `compensation_received`, `salvage_proceeds` | Σ of the flows |
| `cash_effect` | `− receipts_removed + receipts_kept_partial + costs_avoided − advance_refunded − supplier_charges + compensation_received + salvage_proceeds` (change against the same plan without the cancellation, before any stress) |
| `net_order_cash` | `advance_retained + receipts_kept_partial + compensation_received + salvage_proceeds − costs_paid − costs_committed − supplier_charges` (the cancelled order's own cash, all dates on or after `as_of`) |

Applied to the candidate series, `final_balance(cancelled) = final_balance(uncancelled) +
cash_effect` when no other stress is active. Every reference case checks this identity.

---

## 6. Output model [P]

```python
class CancellationEffect(Frozen):
    cancellation_id: str
    source: Literal["recorded", "what_if"]
    target_scope: Literal["order", "baseline"]
    applicable: bool                 # false for the decline plan under order scope
    attributed_to: Literal["baseline", "order"]
    receipts_removed_minor: int
    receipts_kept_partial_minor: int
    advance_received_minor: int
    advance_refunded_minor: int
    advance_retained_minor: int
    advance_refund_applicable: bool  # false when a refund was entered but this plan has no advance
    costs_paid_minor: int
    costs_committed_minor: int
    costs_avoided_minor: int
    supplier_charges_minor: int
    compensation_received_minor: int
    salvage_proceeds_minor: int
    cash_effect_minor: int           # signed
    net_order_cash_minor: int        # signed
    unrecovered_spend_minor: int     # max(0, -net_order_cash); see section 12
    confirmed_loss_minor: int        # only when the owner declares written_off
```

`ScenarioMetrics.cancellations: list[CancellationEffect] | None`, `null` without
cancellations, so inputs without cancellations keep `engine-0.3.0` output except the version
string. None of these figures is added to profit, and none is called a permanent loss (U8).

---

## 7. Independently hand-calculated reference cases

Calculated by hand before any implementation, then the daily balances were re-added with a
throwaway script that does not import the engine (arithmetic check only). They are the
proposed expected results for EN-06 tests.

**Starting point "C-base"** = EN-07's D-base: `as_of` 1 Dec 2026, opening **800,000**,
reserve **100,000**. Baseline: payroll 200,000 out on 10 Dec (confirmed); `ar1` 150,000 in on
20 Dec (expected). Order 600,000; delivery 15 Dec; terms delivery + 30 days, so the receipt is
on **14 Jan**. Costs: `sup1` supplier 350,000 on 5 Dec (deferrable), `lab1` labour 50,000 on
12 Dec; `inv1` existing inventory excluded. Deposit grid {0, 30}, lead 7 days, concession 50
bps per 10 %. `scan_days` 5. Horizon end **23 Feb 2027** (20 Dec + 30 + 5 + 30).

Baseline (decline) series: 800,000; 10 Dec 600,000; 20 Dec close 750,000. Lowest baseline
trough 600,000, so the floor is R = 100,000 on every day.

**Plan `dep30`**: concession 150 bps → 9,000; net revenue 591,000; deposit 30 % = **177,300**
on 8 Dec (1 Dec + 7); final receipt **413,700** on 14 Jan.

Uncancelled, base scenario:

| Plan | Lowest | Final | Profit |
|---|---|---|---|
| `accept_as_is` | 200,000 on 12 Dec | 950,000 | 200,000 |
| `dep30` | 377,300 on 12 Dec | 941,000 | 191,000 |

All cancellations below are **what-if** in the downside scenario (no other stress), unless
stated.

### C1: full cancellation after the supplier is paid; labour avoided

C = 11 Dec. `sup1` (5 Dec) is paid. `lab1` (12 Dec) → `avoided`. No advance (accept as
offered). Receipt 600,000 removed.

| Day | Trough | Close |
|---|---:|---:|
| 5 Dec | 450,000 | 450,000 |
| 10 Dec | 250,000 | 250,000 |
| 20 Dec | 250,000 | 400,000 |

- Lowest **250,000** on 10 Dec; feasible; gap 0; shortage days 0. Final **400,000**.
- `receipts_removed` 600,000; `costs_paid` 350,000; `costs_avoided` 50,000.
- `cash_effect` = −600,000 + 50,000 = **−550,000** (950,000 − 550,000 = 400,000 ✓).
- `net_order_cash` = −350,000. Base profit stays 200,000 (U3).

### C2: deposit received, half refunded, labour committed, goods resold

Plan `dep30`. C = 9 Dec. Deposit 177,300 received on 8 Dec. `advance_outcome = refunded`, one
refund 5,000 bps on 15 Dec: `apply_bps(177,300.00, 5000)` = **88,650**. `lab1` →
`committed`. Salvage: goods resold 200,000 on 31 Dec (expected). Final receipt 413,700
removed.

| Day | Trough | Close |
|---|---:|---:|
| 5 Dec | 450,000 | 450,000 |
| 8 Dec | 450,000 | 627,300 |
| 10 Dec | 427,300 | 427,300 |
| 12 Dec | 377,300 | 377,300 |
| 15 Dec | 288,650 | 288,650 |
| 20 Dec | 288,650 | 438,650 |
| 31 Dec | 438,650 | 638,650 |

- Lowest **288,650** on 15 Dec (earliest of the tie with 20 Dec); feasible. Final **638,650**.
- Advance received 177,300, refunded 88,650, retained 88,650. Paid 350,000; committed 50,000;
  salvage 200,000; removed 413,700.
- `cash_effect` = −413,700 − 88,650 + 200,000 = **−302,350** (941,000 − 302,350 = 638,650 ✓).
- `net_order_cash` = 88,650 + 200,000 − 350,000 − 50,000 = **−111,350**
  (= 638,650 − baseline final 750,000 ✓).

### C3: cancellation before the supplier is paid, with a supplier cancellation charge

Accept as offered. C = 3 Dec. `sup1` (5 Dec) → `avoided`, with a
`supplier_cancellation_charge` 70,000 on 5 Dec. `lab1` → `avoided`. Receipt removed.

| Day | Trough | Close |
|---|---:|---:|
| 5 Dec | 730,000 | 730,000 |
| 10 Dec | 530,000 | 530,000 |
| 20 Dec | 530,000 | 680,000 |

- Lowest **530,000** on 10 Dec; feasible. Final **680,000**.
- Avoided 400,000; charge 70,000; removed 600,000.
- `cash_effect` = −600,000 + 400,000 − 70,000 = **−270,000** (950,000 − 270,000 = 680,000 ✓).
- `net_order_cash` = **−70,000**.

### C4: cancellation causes an order-caused breach; a retained deposit prevents it

C-base plus a confirmed baseline `rent` 350,000 out on **20 Jan**. Horizon end becomes
**26 Mar 2027** (20 Jan + 65). Baseline: 800,000; 10 Dec 600,000; 20 Dec 750,000; 20 Jan
400,000. Floor R = 100,000 throughout.

Uncancelled `accept_as_is`: lowest 200,000 on 12 Dec, final 600,000, feasible.

Cancellation (downside): C = 11 Dec, `lab1` → `avoided`, receipt removed.

| Plan | Key days | Result |
|---|---|---|
| `accept_as_is`, no advance | 5 Dec 450,000; 10 Dec 250,000; 20 Dec 400,000; **20 Jan 50,000** | Lowest **50,000** on 20 Jan; headroom −50,000; first shortfall 20 Jan; **infeasible**: 66 order-caused days (20 Jan to 26 Mar), `max_funding_gap` **50,000**. Final 50,000 |
| `dep30`, `advance_outcome = retained` | 8 Dec 627,300; 10 Dec 427,300; 20 Dec 577,300; 20 Jan 227,300 | Lowest **227,300** on 20 Jan; feasible. Final 227,300. `net_order_cash` = 177,300 − 350,000 = −172,700 |

So a downside scenario holding this cancellation would cost `accept_as_is` its downside
resilience, while `dep30` keeps it. This is the case that shows why the scenario is useful.

### C5: recorded cancellation of an accepted order already in the baseline

C-base, where `ar1` (150,000 in, 20 Dec) is an accepted order's receivable, plus that order's
supplier payable `ap9` 60,000 out on **18 Dec** (confirmed). Recorded cancellation, baseline
scope, C = 15 Dec, `baseline_event_ids = [ar1, ap9]`, `ap9` → `avoided`, no advance.

| Series | Uncancelled | Cancelled |
|---|---|---|
| Baseline | 10 Dec 600,000; 18 Dec 540,000; 20 Dec 690,000 | 10 Dec 600,000; flat at 600,000 |
| Candidate `accept_as_is` | lowest 140,000 on 18 Dec; final 890,000 | lowest **200,000** on 12 Dec; final **800,000** |

- The transformation runs on both series (recorded, every scenario). Floor stays R; the new
  order is not blamed; feasible in every scenario. `attributed_to = baseline`.
- `receipts_removed` 150,000; `costs_avoided` 60,000; `cash_effect` = **−90,000**
  (890,000 − 90,000 = 800,000 ✓); `net_order_cash` 0.

### C6: validation cases (each rejected or warned, no numbers produced)

| Case | Input | Expected |
|---|---|---|
| C6a | Order-scope cancellation in `known_cancellations` | `E-CANCELLATION-SCOPE` |
| C6b | Future cost `lab1` with no disposition | per U2 (recommended `E-CANCELLATION-UNCLASSIFIED-COST`) |
| C6c | `avoided` on `sup1` when C is after 5 Dec | `E-CANCELLATION-AVOIDED-PAST` |
| C6d | Refunds of 6,000 + 5,000 bps | `E-CANCELLATION-REFUND-EXCEEDS` |
| C6e | A flow dated before C, or before `as_of` | `E-DATE-ORDER` / `E-DATE-IN-PAST` |
| C6f | Salvage `ref` equal to a baseline event's `invoice_ref` | `E-DUPLICATE-CANCELLATION-FLOW` |
| C6g | `baseline_event_ids` names an unknown id, a loan event, or an id already in another cancellation | `E-CANCELLATION-TARGET` / `E-DUPLICATE-CANCELLATION` |
| C6h | Deposit dishonoured (`not_cleared`) and the order cancelled with a refund, same scenario | `E-CANCELLATION-REFUND-DISHONOURED` (U9) |
| C6i | `advance_outcome = refunded` with no refund flow, or refund flows with `retained` | model validation error |

---

## 8. Edge cases and validation requirements

| Edge | Rule [P] |
|---|---|
| C on the same day as a receipt or cost | "On or after C" is affected; "before C" has happened (U4) |
| C before `as_of` | Allowed for recorded cancellations only. Only events on or after `as_of` exist, so all are treated as on or after C |
| C after every order event | Nothing to remove; effect reported with zeros; warning `W-CANCELLATION-NO-EFFECT` |
| Plan without a deposit and a refund entered | Refund not applicable for that plan (`advance_refund_applicable: false`) |
| Decline plan under order scope | `applicable: false`; series unchanged |
| Deferred cost under a supplier extension | The disposition applies to the cost id; its date for the before/after-C test is the **scheduled date in that plan** (after extension), since that is when it would be paid |
| Partial cancellation (`kept_receipt_bps > 0`) | Single-stage orders only (current engine); the kept part stays on the receipt's date |
| Financing drawn for the order | Not a target; repayments remain (2.1) |
| Flow dates beyond the 1,095-day ceiling | `analysis_limit`, as today |
| Aggregate bound | Cancellation flows count towards the 2,000-event limit |
| No cancellations | Input hash and every output identical to `engine-0.3.0` apart from the version string (equivalence check, section 10) |

---

## 9. Decisions that need your approval

| # | Question | Recommendation |
|---|---|---|
| U1 | Support both recorded (baseline scope only) and what-if (order or baseline scope) cancellations? | Yes, as EN-07 U1 |
| U2 | A future order cost with no disposition: block, or treat as committed? | **Block** (`E-CANCELLATION-UNCLASSIFIED-COST`). Treating it as committed is cautious for cash but would invent a contract fact |
| U3 | Leave base profit unchanged and report cancellation money separately? | Yes, as EN-07 U3. A cancellation is a scenario, not the plan |
| U4 | Tie rule: an event dated exactly on C is affected (removed/needs a disposition)? | Yes ("on or after C") |
| U5 | Support partial cancellation through `kept_receipt_bps` now? | Yes, single stage only; or defer and require 0 if you prefer a smaller first step |
| U6 | Do kept order receipts and committed costs still get delay, haircut and overrun in their scenario? | Yes: the scenario's meaning stays the same for events that remain; removed events and new flows are not stressed |
| U7 | Recorded cancellation path: the engine transforms the accepted order's baseline events (backend keeps obligations and sends the cancellation), or the backend edits obligations itself? | Engine transformation: one place for the rule, and the effect is reported. Needs BE-10-style work by Pantha either way |
| U8 | Never label any amount a permanent loss; report `net_order_cash` and its parts only? | Yes. Unsold goods and unsettled claims may still turn into cash after the horizon |
| U9 | Refund of an advance whose cheque was dishonoured in the same scenario: block? | Block; ask the owner which is true |
| U10 | Customer compensation and supplier charges are absolute amounts (same in every plan)? | Yes; they come from the contract or agreement, not from the order plan. Never computed from Contract Act s.74 |
| U11 | Release as `engine-0.4.0`? | Yes (section 10) |

---

## 10. Calculator versioning and regression strategy

- New calculator version **`engine-0.4.0`**. The result shape gains
  `ScenarioMetrics.cancellations` (nullable). The input shape gains two nullable fields that
  normalise empty lists to `None`, so the input hash of any input without cancellations is
  unchanged.
- Extend `backend/tests/engine/check_legacy_equivalence.py` (or add a sibling check) so that
  every existing reference case, audit case and EN-07 fixture D1–D6i produces output
  identical to `engine-0.3.0` apart from `calculator_version` and the null `cancellations`
  field.
- New fixtures in `docs/architecture/orderfit/fixtures/cancellation/` (C1–C6i) with a
  README, built from section 7 by hand. Their `expect` blocks are never regenerated from
  engine output; a change needs a new version and a hand-checked reason.
- New `backend/tests/engine/test_cancellation.py`: fixtures, the identity
  `final(cancelled) = final(uncancelled) + cash_effect`, determinism, empty-list hash
  stability, ordering with dishonours (C6h and a not-applicable dishonour), and the
  existing `test_engine_boundaries.py` import rules.
- Existing D1–D6i, H-cases and reference fixtures stay untouched.

---

## 11. Future integration requirements for Pantha

These are not part of EN-06 and need their own task (BE-10 or a new one):

1. **Persist cancellations** as immutable records: order, date C, who entered it, evidence,
   and the dispositions and flows. Corrections create a new revision, not an edit.
2. **Map accepted orders to their baseline events.** `services/order_acceptance.py` already
   stores `accepted_order_id` on each `mobile.obligation`, and `services/evaluations.py`
   passes the obligation id as `EventInput.id`. A recorded cancellation needs those ids in
   `baseline_event_ids`. The link itself is not passed to the engine today.
3. **One source rule** (2.2): do not delete or edit an accepted order's obligations when a
   cancellation is recorded; send the cancellation instead (if U7 is accepted).
4. **Roles:** decide who may record a cancellation, enter a refund, a supplier charge,
   compensation or a sale (compare EN-07 U4).
5. **Contract and app:** expose `CancellationEffect` in the evaluation contract (with Tayeb,
   FE) and keep the generated mobile types aligned.
6. **Observation, not a change request:** accepted-order receivables are mapped as
   `ar_collection` with certainty `confirmed` by default, so the AR-delay stress never moves
   them. That may be intended; it affects how stresses treat accepted orders.

---

## 12. Decision record and implementation (2026-11-26)

All of U1–U11 are approved, with three refinements from the product owner:

| # | Refinement | Implemented as |
|---|---|---|
| U4 | Payments that already happened are kept, including ones made **on** the cancellation date. Rules apply only to unpaid events. Ambiguous status is asked, not guessed | An event dated on the date needs a status (`settled`, `unpaid`, `committed`, `avoided`); without one the result is `needs_input` (`E-CANCELLATION-STATUS-UNKNOWN`). Events before the date are history |
| U8 | Explicit partial write-offs; unrecovered spend, confirmed write-offs, cash impact and projected profit stay separate; zero confirmed loss is not zero damage | `unrecovered_spend`: `open` / `partly_written_off` + `written_off_amount` / `written_off`. Reported `unrecovered_spend_minor`, `confirmed_loss_minor` (capped at unrecovered spend, `write_off_capped`), `still_unrecovered_minor`, `cash_effect_minor`; `net_profit` unchanged |
| U9 | Refunds are checked against money actually received and kept, counting confirmed cheque recoveries; only refunds above that are blocked | `refundable_received` = settled receipts (a dishonoured one counts only its **confirmed** recoveries) + `received_before_as_of`. Above it: `blocked_data_conflict` (`E-CANCELLATION-REFUND-EXCEEDS`). Cases C6h and C6i |

**Changes from the section 4 proposal:** `cost_dispositions` became `statuses` (covers
receipts on the date too); refunds use `bps_of_received` (the money actually received, not
only the deposit); `received_before_as_of` and `paid_before_as_of` were added for accepted
orders whose money is already in the opening balance; `advance_outcome` has no `none`.
Partial cancellation keeps `kept_receipt_bps` of **each** unpaid target receipt.

**Code:** `engine/cancellation.py` (transformation, validation, reporting); `models.py`
(`EventStatus`, `CancellationFlow`, `Cancellation`, `CancellationEffect`); `events.py` and
`timeline.py` (both series, before any stress); `horizon.py`; `validation.py`; `analyse.py`
(version, result mapping, plan-level conflicts).

**Version:** `engine-0.4.0`. Inputs without cancellations keep their input hash and give
output identical to `engine-0.3.0` apart from the version string (39 inputs compared, and
`check_legacy_equivalence.py` against `engine-0.2.1`).

**Fixtures:** `fixtures/cancellation/` (14 files, C1–C6i). **Tests:**
`backend/tests/engine/test_cancellation.py`.

---

## 13. What is not established

- Whether a particular customer advance is refundable, or a supplier contract cancellable
  without charge. That is a contract fact for each order (L1–L6, P3).
- Any typical Bangladesh refund share, cancellation charge or resale value for SME orders.
- The accounting entries for a cancellation (revenue reversal, refund liability, inventory
  write-down). They do not change the cash series and are outside the engine.
- Tax, VAT or customs effects of a cancelled order. Not researched.
