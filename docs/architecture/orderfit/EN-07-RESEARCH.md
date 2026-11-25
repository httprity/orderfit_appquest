# EN-07 research: cheque-dishonour scenario

**Status:** accepted as the working implementation reference on 2026-11-26. Implemented at
engine level in `engine-0.3.0` (see section 12). Not integrated end to end: BE-10, the
confirmed-input contract and the app are still to come.
**Author:** Samprity (Financial Engine & AI), 2026-11-25.
**Task:** EN-07: "Engine scenario removes or delays a named receipt and adds charges;
independent test plus reference case" (`docs/appquest/tasks.json`).
**Reference:** [FINANCIAL-METHODOLOGY.md](FINANCIAL-METHODOLOGY.md), engine `engine-0.2.1`
in `backend/orderfit_mobile/engine/`.

Each statement is labelled with one of three tags:

| Label | Meaning |
|---|---|
| **[S]** | Stated in a source listed in section 1. The section number or page is given. |
| **[A]** | Established accounting practice, from the accounting sources in section 1 |
| **[P]** | OrderFit product decision, proposed here. **Not** a banking or accounting fact. |

No recovery period, bank charge or recovery percentage is assumed anywhere. Every one of
them is an explicit input.

---

## 1. Verified principles and citations

Sources read on 2026-11-25.

### 1.1 Bangladesh Bank: BACPS Operating Rules & Procedures

**Document:** *Bangladesh Automated Cheque Processing System (BACPS) V 2.0, Operating Rules &
Procedures*, Bangladesh Bank, 48 pages
([PDF](https://www.bb.org.bd/aboutus/regulationguideline/psd/bacps_v2.0.pdf)). The text
gives no issue date. It refers to the Bangladesh Payment and Settlement Systems
Regulations, 2014. The text was extracted from the PDF with `pypdf`.

| # | Rule (paraphrase; short quotes) | Where |
|---|---|---|
| B1 | Clearing runs in sessions with fixed cut-offs per day: Regular Value presentment 12:30, return 17:00, settlement 17:01; High Value presentment 12:00, return 15:00, settlement 15:01. Sessions may be rescheduled by the clearing house. | Part II §1.3, p.34 |
| B2 | Settlement between banks is net and "final and irrevocable when posted". | Part I §2.10, p.18 |
| B3 | Banks "must post the transaction (debit or credit) to their customers' account on the Settlement Date". | Part I §2.11, p.18 |
| B4 | A paying bank that refuses payment returns the item with a return reason code within the return cut-off. Returns after the cut-off are automatically rejected. An item not returned within the return period "will be deemed to have been accepted". | Part I §6.4–6.5, p.26; Part II §6.4, p.44 |
| B5 | Bangladesh Bank may extend a bank's return period on request; the clearing length of items drawn on it increases accordingly. | Part II §6.5, p.45 |
| B6 | A paying bank that misses the return cut-off for unavoidable reasons notifies a stop payment to the presenting bank on the same business day. A presenting bank that receives a late stop-payment request stops payment "subject to non-payment of the customer's account". | Part I §2.12.1(f), p.19; §2.3.3(l), p.16 |
| B7 | A cheque returned for "Insufficient fund" may be re-presented within the cheque's validity, at most **twice** (three presentments in total). After that it is marked "cancelled" and returned to the depositing customer. | Part I §6.15, p.27; §6.7, p.26; Part II §3.7, p.38 |
| B8 | A cheque presented more than six months after its issue date may be returned as "Cheque out of date". | Part I §6.14, p.27 |
| B9 | Annexure 2 lists 29 return reason codes, each marked re-presentable (R) or not (N). Examples: 1 Insufficient fund (R); 3 Stale cheque (N); 4 Post-dated/undated (R); 5 Drawer's signature differs (N); 6 Payment stopped by drawer (N); 15 Account closed/dormant/blocked (N); 24 Not arranged for / credit limit exceeded (R). | Annexure 2, p.48 |
| B10 | Bangladesh Bank charges **banks** fees for processing instruments and may fine them (including for "insufficient fund"). Presenting banks agree to pay clearing charges and to ensure customers are not overcharged. The document does **not** set the charge a bank takes from its own customer for a returned cheque. | Part I §2.14–2.15, p.20; §2.3.3(k), p.16 |
| B11 | Disputes about a returned or settled item are raised between banks within five working days. | Part I §7.1, p.29 |
| B12 | "Business Day" excludes weekly holidays and approved bank holidays; BACPS operates on normal banking days. | Part I §1.5 def. 14, p.11; §2.8, p.18 |

### 1.2 Bangladesh Bank: Payment Systems page

[Payment Systems](https://www.bb.org.bd/en/index.php/financialsystems/paysystems):

- BACPS, in operation since October 2010, is the cheque clearing system. It uses cheque
  imaging and truncation and runs in batch mode, with settlement at pre-fixed times.
- **High Value** clearing is for cheques of Tk 5,00,000 or more; other cheques go through
  **Regular Value** clearing.
- The page shows the same cut-offs as B1, "at present". **[S]**
- The page says nothing about return charges.

### 1.3 Negotiable Instruments Act, 1881

**Section 138, dishonour of cheque**
([bdlaws](https://bdlaws.minlaw.gov.bd/act-46/section-1519.html)) **[S]**

The offence applies when a cheque is returned unpaid because funds are insufficient or the
arranged amount is exceeded, and all three provisos hold:

| Proviso | Condition |
|---|---|
| (a) | The cheque was presented "within a period of six months" of being drawn, or within its validity, whichever is earlier |
| (b) | The payee gave written notice of demand "within thirty days" of the bank's information that the cheque was returned |
| (c) | The drawer did not pay within thirty days of receiving the notice |

- **Sub-section (1A):** notice is served by delivery, by registered post with
  acknowledgement due, or by publication in a daily Bangla national newspaper.
- **Penalty:** up to one year's imprisonment, or a fine up to three times the cheque
  amount, or both.
- **Sub-section (2):** a fine realised pays the holder up to the cheque's face value.
- **Sub-section (3):** the holder keeps the right to claim any unrealised amount through
  the civil court.

**Section 141(b), cognizance of offences**
([bdlaws](https://bdlaws.minlaw.gov.bd/act-46/section-1523.html)) **[S]**

The complaint must be made "within one month" of the date the cause of action arises under
proviso (c).

These are **legal deadlines for the payee's claim, not dates when money arrives**.
Nothing in them says when, or whether, the drawer pays.

### 1.4 Accounting references

| # | Principle | Source |
|---|---|---|
| A1 | A customer cheque returned for insufficient funds is deducted on the **book** side of the bank reconciliation. The entry is **debit Accounts Receivable, credit Cash**, so the customer owes the amount again. | OpenStax, *Principles of Accounting Vol. 1*, [§8.6](https://openstax.org/books/principles-financial-accounting/pages/8-6-define-the-purpose-of-a-bank-reconciliation-and-prepare-a-bank-reconciliation-and-its-associated-journal-entries) (worked example, $2,200 returned cheque) |
| A2 | Bank service charges are recorded as an expense: debit Bank Service Charges, credit Cash. | OpenStax §8.6; AccountingCoach, [Bank Reconciliation](https://www.accountingcoach.com/bank-reconciliation/explanation) ("debit to Bank Fees Expense") |
| A3 | Returned cheques and bank fees are bank-statement items that must be brought into the company's records. Deposits in transit are receipts recorded in the books but not yet processed by the bank. | AccountingCoach, Bank Reconciliation; OpenStax §8.6 |
| A4 | A receivable that will not be collected becomes a bad-debt (credit-loss) expense. Companies estimate the uncollectible part with an allowance. | AccountingCoach, [Accounts Receivable and Bad Debts Expense](https://www.accountingcoach.com/accounts-receivable-and-bad-debts-expense/explanation) |
| A5 | IFRS 9 contains impairment requirements based on expected credit losses on financial assets, added in July 2014. | IFRS Foundation, [IFRS 9](https://www.ifrs.org/issued-standards/list-of-standards/ifrs-9-financial-instruments/) |
| A6 | Revenue is recognised when earned; cash may be collected later. A late receipt changes cash timing, not the revenue already earned. | AccountingCoach, [Cash Flow Statement](https://www.accountingcoach.com/cash-flow-statement/explanation); AccountingCoach, AR and Bad Debts |

**Searched but not read:**

- ACCA technical articles on bank reconciliation: the URL returned HTTP 404.
- ACCA F3/FFA examiner's report (December 2017): the PDF text could not be extracted.
- No source was found that says whether the payee or the drawer bears a returned-cheque
  charge in Bangladesh. See 2.4.

---

## 2. Research findings (questions 1–8)

### 2.1 Lifecycle of an incoming cheque

```
expected receipt ──► cheque received ──► deposited / presented (session date)
                                             │
                     ┌───────────────────────┴───────────────────────┐
              paid in the session                        returned by the return cut-off
       settled; customer credited on                with reason code (Annexure 2)
       the settlement date (B2, B3)                           │
                                                ┌─────────────┴──────────────┐
                                     reason re-presentable (R)        not re-presentable (N)
                                     re-presented ≤ 2 times           cheque is dead as a
                                     within validity (B7, B8)         clearing item
                                                │                            │
                                   paid ◄───────┴──► cancelled ──► recovery outside clearing:
                                                                  drawer pays directly, or
                                                                  NI Act s.138 / civil claim
                                                                  (1.3), or never
```

- **[S]** Presentment, return and settlement happen within one clearing session (B1, B4).
- **[S]** A customer's account is credited on the settlement date (B3).
- **[S]** An item not returned within the return period is deemed accepted (B4).
- **[P]** For OrderFit, the cash event of a cheque is its **settlement date**, which the
  owner enters as the receipt date. The engine already uses calendar days only (L-02); it
  does not derive banking days.

### 2.2 An expected receipt that never clears versus a credit that is reversed

| Case | What happened to cash | Source | OrderFit transformation [P] |
|---|---|---|---|
| **Not cleared** (the normal BACPS case) | The cheque is returned within the session, before settlement. The expected inflow never reaches the account. | B1, B3, B4 | Remove the expected inflow from its date |
| **Credited, then reversed** | The account was credited, and the amount is later debited back, for example after a late stop payment (B6), a bank dispute (B11) or an extended return period (B5). | B5, B6, B11 | Keep the original credit (it may already be in the opening balance) and add an **outflow** of the same amount on the reversal date |

**[S]** BACPS describes the second case only as an exception: settlement is final, and late
items are deemed accepted. **[P]** OrderFit should support it, but only when the owner
records an actual reversal. It is never a default reading of "dishonoured".

### 2.3 Full, partial, delayed and no recovery

All amounts are those the owner enters. **[A]** gives the accounting meaning; **[P]** gives
what the engine shows.

| Outcome | Cash | Accounting [A] | Engine output [P] |
|---|---|---|---|
| Full recovery on date r | Inflow A on r | Receivable reinstated, then settled (A1) | Timing effect only, plus charges |
| Partial recovery | Inflows Σ r_k < A | Receivable remains for A − Σ r_k (A1); a credit loss only if judged uncollectible (A4, A5) | `unrecovered` = A − Σ r_k, shown as **outstanding**, not as a loss |
| Delayed recovery | Inflow on a later date | Same as full or partial, later | Same as above, on the later date |
| No recovery, owner declares it irrecoverable | No inflow | Write-off: bad-debt expense (A4) | `unrecovered`, flagged **irrecoverable** by an authorised person |
| Recovery unknown | No dated inflow | Receivable still outstanding (A1) | Not in cash within the horizon (conservative), shown as **outstanding, undated** |

**[P]** "Unknown" and "none" are different inputs. The engine never treats a missing recovery
date as a write-off, or a write-off as a missing date.

### 2.4 Bank return charges

- **[S]** Bangladesh Bank charges the **banks** clearing fees and fines (B10). It tells banks
  not to overcharge customers (B10).
- **[S]** BACPS does not set what a bank charges its customer for a returned cheque.
- **No source read** says whether the **payee business** or the **drawer** bears the
  return charge. That depends on each bank's schedule of charges and on the contract
  between the parties. The engine must not encode either answer.
- **[A]** A charge actually debited to the business's account is a bank-charge expense (A2).
- **[P]** A charge is an explicit dated outflow with an amount the owner enters, normally
  taken from the bank statement. If the owner expects to recover it from the drawer, that
  is a separate explicit expected inflow. It is never netted off the charge.

### 2.5 Cash reduction, outstanding receivable and permanent loss

| Concept | Meaning | Where it appears |
|---|---|---|
| Cash-flow reduction | The balance on each day after the dishonour, compared with the plan | Daily series, lowest balance, funding gap |
| Outstanding receivable | Amount still owed by the drawer: A − recovered so far | `unrecovered` per dishonour, at the horizon end |
| Permanent loss | The part the owner has declared irrecoverable, plus charges not recovered | Reported separately; not inferred |

**[A]** The three are different (A1, A4, A6). A day's cash shortfall is not a loss, and an
outstanding receivable is not cash. **[P]** The engine reports all three separately and
never merges them into one figure.

### 2.6 Bangladesh timelines: what they are and are not

| Timeline | Source | Engine use [P] |
|---|---|---|
| Return within the same session (17:00 RV, 15:00 HV) | B1, B4 | The "not cleared" date is the expected settlement date |
| Re-presentment at most twice, within validity | B7, B8 | Validation: more than two re-presentment recoveries is a warning. A recovery by re-presentment after the cheque's validity is a warning, if the issue date is supplied. |
| Return reason code R/N | B9 | Validation: a "re-presentment" recovery for an N code is a warning |
| Six-month validity | B8; s.138(a) | Validation only |
| Notice within 30 days; drawer has 30 days after notice | s.138(b),(c) | Shown as information; **never** used to generate a recovery date |
| Complaint within one month of the cause of action | s.141(b) | Information only |

**[P]** No legal or clearing timeline produces a recovery event. A recovery exists only if
the owner enters its date and amount.

### 2.7 Interaction with the baseline-relative reserve

**Current rule** (methodology R-02): the order fails on day t if
`trough_candidate(t) < min(R, trough_baseline(t))`, with both series built under the same
scenario.

**[P]** The dishonour is applied by the same transformation to **both** series:

| Target of the dishonour | Baseline series | Candidate series | Effect on order feasibility |
|---|---|---|---|
| A baseline receipt (another customer's cheque, `ar_collection` or other inflow) | changed | changed | The order is **not blamed** for the drop. It can still become infeasible where its own payments now push cash below the reserve (case D4). |
| The order's own receipt (deposit or final receipt) | unchanged (no order events) | changed | The whole effect is order-caused (case D3) |

**[P]** This follows from the existing design without changing the rule. The transformation
must therefore run inside the scenario step that already feeds both series
(`stress.apply_scenario`, and the baseline recomputation in `timeline.scenario_metrics`).

### 2.8 Double counting, targeting and stress interactions

| Risk | Example | Rule [P] |
|---|---|---|
| Recovery also entered as a new baseline receipt | BE-10 records the drawer's later payment as an `ar_collection`, and the dishonour also lists it as a recovery | A recovery comes from one source only. A baseline inflow that shares a `recovery_ref` with a dishonour recovery is rejected (`E-DUPLICATE-RECOVERY`). |
| Charge also entered as a baseline cash event | The bank-statement charge is imported as an `other` outflow and as a dishonour charge | Same rule with `charge_ref` (`E-DUPLICATE-CHARGE`) |
| Two dishonours on one receipt | The same cheque is entered twice | Each target is dishonoured at most once (`E-DUPLICATE-DISHONOUR`). Re-presentments are recoveries of that one dishonour. |
| Wrong target | The target is an outflow, a loan draw, an unknown id, or a split receipt | The target must be an existing **inflow** of kind `ar_collection`, `order_deposit`, `order_final_receipt` or `other` (`E-INVALID-TARGET`) |
| Order receipt amount depends on the strategy | The deposit is 30 % in one plan and 0 % in another, so no deposit exists | A dishonour on `order_deposit` applies only to strategies that have a deposit. Recoveries on order receipts are entered in **bps of the dishonoured amount**, because the amount differs per plan. |
| Existing stress also moves or cuts the target | Customer delay or haircut on the final receipt, AR delay on a collection, deposit-follows-delay | The dishonoured target is **excluded** from delay and haircut. Its recoveries and charges are explicit, dated events of new kinds that no stress moves. This removes double shifting and haircut-on-dishonour. |
| Recovery more than the cheque | Σ r_k > A | Rejected (`E-RECOVERY-EXCEEDS`) |
| Dates out of order | A recovery before the dishonour; a dishonour before the target date; anything before `as_of` | Rejected (`E-DATE-ORDER`, existing `E-DATE-IN-PAST`) |
| Events beyond the horizon | A recovery in six months' time | The horizon must cover every recovery and charge date. Beyond the 1,095-day ceiling the result is `analysis_limit`, as today. |
| Reversal of a credit that is already in the opening balance | Credited before `as_of`, reversed after | Allowed. The reversal is an outflow on or after `as_of`; the original credit is not re-added. |

---

## 3. How it maps onto the current engine

Engine facts from `backend/orderfit_mobile/engine/`, which is identical to the legacy
engine:

| Engine part | Today | What EN-07 needs |
|---|---|---|
| `models.EventInput.kind` | 20 fixed kinds; no cheque or charge kinds | Add `cheque_return` (out, reversal), `cheque_recovery` (in), `bank_charge` (out) |
| `models.Stress` | delay, AR delay, overrun, haircut, deposit-follows | Add `dishonours: list[Dishonour]` (decision U1) |
| `events.build_events` | baseline + order events → `apply_scenario` → + financing | Unchanged order of steps; the dishonour runs inside `apply_scenario`, so it can target order receipts (ids `order_deposit`, `order_receipt_1`) |
| `stress.apply_scenario` | moves or cuts non-confirmed receipts by kind | Skip dishonoured targets for delay and haircut; then apply the dishonour transformation (section 4) |
| `timeline.scenario_metrics` | recomputes the baseline with `apply_scenario` | No change; the baseline gets the same dishonour automatically |
| `horizon.horizon_end` | covers shifted receipts, costs, deposits, loans | Add recovery, charge and reversal dates |
| `validation.validate_case` | dates, duplicates, anchors | Add the target and reference rules in 2.8 |
| `tolerance.delay_scan`, `ranking_by_delay` | build their own scenario dicts without the new field | Decide whether dishonours apply in the delay scan (decision U1) |
| Profit (`evaluation.py`) | base-scenario profit only (P-02) | No change in EN-07. Report unrecovered and charges separately (decision U3) |

Every change alters engine output for inputs that use dishonours. Inputs without
dishonours must stay byte-identical. The release is `engine-0.3.0`, with the existing
fixtures and H1–H8 unchanged.

## 4. Proposed engine-local input model [P]

```python
class Recovery(Frozen):
    date: Date
    amount: Positive | None = None          # for baseline targets
    bps_of_target: Bps | None = None        # for order receipts (amount varies by plan)
    via: Literal["re_presentment", "direct_payment", "legal_recovery", "other"]
    recovery_ref: str | None = None         # BE-10 record id, for duplicate checks
    # exactly one of amount / bps_of_target

class Charge(Frozen):
    date: Date
    amount: Positive                        # from the bank statement; never defaulted
    charge_ref: str | None = None

class Dishonour(Frozen):
    id: str
    target_event_id: str | None             # baseline event id, "order_deposit" or "order_receipt_1"
    mode: Literal["not_cleared", "reversed"]
    reversed_amount: Positive | None = None  # only for "reversed" with no in-horizon target
    reversal_date: Date | None = None        # only for "reversed"
    return_reason_code: Annotated[int, Field(ge=1, le=29)] | None = None   # BACPS Annexure 2
    cheque_issue_date: Date | None = None    # validity checks only
    recoveries: list[Recovery] = Field(default_factory=list, max_length=10)
    charges: list[Charge] = Field(default_factory=list, max_length=10)
    remainder: Literal["outstanding", "irrecoverable"]   # required, never inferred
```

Nothing has a financial default. An empty `recoveries` list means "no dated recovery".
`remainder` says whether the rest is still owed or written off.

## 5. Formulas and event transformations [P]

Let `t` be the target receipt with date `d_t` and amount `A`. `A` is the scenario-adjusted
amount, before any haircut, because the target is excluded from the haircut.

**Not cleared**

```
events' = events − {t}
        + { (r_k.date, r_k.amount, in,  cheque_recovery) }   for each recovery
        + { (c_j.date, c_j.amount, out, bank_charge) }       for each charge
```

**Reversed**

```
events' = events                                   (original credit stays, or is in B0)
        + { (reversal_date, A, out, cheque_return) }
        + recoveries and charges as above
```

`A = t.amount`, or `reversed_amount` when the credit happened before `as_of`.

**Recovery amounts on order receipts** (bps): `r_k = apply_bps(A, bps_k)`. If Σ bps_k =
10,000, the last recovery is `A − Σ earlier r_k`, so the parts sum exactly (the existing
`split_exact` principle). Σ bps_k ≤ 10,000.

**Reported per dishonour and scenario**

```
recovered_in_horizon = Σ r_k with r_k.date ≤ H_end
unrecovered          = A − recovered_in_horizon
charges_total        = Σ c_j
cash effect on day d = −A·[d ≥ d_t]           (not cleared)  |  −A·[d ≥ reversal_date] (reversed)
                       + Σ r_k·[d ≥ r_k.date] − Σ c_j·[d ≥ c_j.date]
permanent_loss       = unrecovered if remainder == "irrecoverable" else 0   (plus charges, see U3)
```

The daily series, lowest balance, funding gap, shortage days and breach intervals are
computed by the existing sweep, unchanged. Same-day outflows still come before inflows,
so a charge or reversal on a receipt day hits the trough first.

## 6. Business rules and assumptions [P]

1. A dishonour is an owner-entered fact or a named stress scenario. It is never inferred
   from a pattern, a customer, the AI or a probability.
2. No recovery date, recovery share or charge amount is ever defaulted.
3. A dishonoured receipt is excluded from every other stress on the same event.
4. Recoveries and charges are not moved by any stress, and their certainty is taken from
   the input. Recoveries default to `assumed` until BE-10 confirms them.
5. Legal and clearing timelines are validation warnings and information only.
6. Who bears a return charge is not encoded. Only charges entered as debits to the
   business are cash.
7. Unrecovered amounts are "outstanding" unless an authorised person marks them
   "irrecoverable" (BE-10 audit trail).
8. The baseline-relative reserve rule is unchanged. Dishonours of baseline receipts move
   the floor with the baseline (2.7).
9. Calendar days only (methodology L-02); banking-day calendars are out of scope.
10. One currency; the cheque must be in the case currency (R-12).

## 7. Independently hand-calculated reference cases

Calculated by hand before any implementation; they are the expected results for EN-07's
tests.

**Starting point "D-base":** audit case H1 with an opening balance of **800,000** (BDT). The
reserve is 100,000. Baseline: payroll 200,000 out on 10 Dec (confirmed); collection `ar1`
150,000 in on 20 Dec (expected). The order is 600,000, received on 14 Jan. Costs:
supplier 350,000 on 5 Dec, labour 50,000 on 12 Dec; existing inventory excluded.

**D-base without any dishonour**, accept as offered. Already confirmed by `engine-0.2.1` on
2026-11-25.

| Day | Trough | Close |
|---|---:|---:|
| 5 Dec | 450,000 | 450,000 |
| 10 Dec | 250,000 | 250,000 |
| 12 Dec | 200,000 | 200,000 |
| 20 Dec | 200,000 | 350,000 |
| 14 Jan | 350,000 | 950,000 |

Lowest 200,000 on 12 Dec, feasible, final balance 950,000, horizon end 23 Feb 2027.

### D1: a baseline cheque is not cleared, no recovery

`ar1` (150,000, 20 Dec) is returned; charge 500 on 20 Dec; `remainder = outstanding`.

| Series | Change | Result |
|---|---|---|
| Candidate | 20 Dec: trough 200,000 − 500 = **199,500**; no inflow; close 199,500. 14 Jan: close 799,500 | Lowest **199,500** on 20 Dec; headroom 99,500 |
| Baseline (same transformation) | 10 Dec 600,000; 20 Dec trough and close 599,500 | Floor stays at the reserve, 100,000 |

- The candidate never goes below the floor: **feasible**, funding gap **0**, shortage days 0.
- Final balance **799,500**, which is 950,000 − 150,000 − 500.
- Unrecovered **150,000** (outstanding); charges 500; permanent loss 0.

### D2: the order's own final receipt is not cleared, partial recovery

The final receipt (600,000, 14 Jan) is returned. Charge 500 on 14 Jan. A recovery of
6,667 bps (`direct_payment`) on 10 Feb gives `apply_bps(600,000.00, 6667)` = **400,020.00**.
`remainder = outstanding`.

| Day | Trough | Close |
|---|---:|---:|
| up to 20 Dec | as D-base | as D-base |
| 14 Jan | 350,000 − 500 = 349,500 | 349,500 (no receipt) |
| 10 Feb | 349,500 | 349,500 + 400,020 = **749,520** |

- Lowest **200,000** on 12 Dec (unchanged); feasible. The baseline has no order events, so
  it is unchanged.
- Final balance **749,520**, which is 950,000 − 600,000 − 500 + 400,020.
- Unrecovered **199,980**; charges 500.
- The whole effect is order-caused but stays above the floor.

### D3: the deposit bounces in a tight plan, full recovery by re-presentment

Use the original H-case opening balance of **500,000** and the 34 % deposit plan, which is
just feasible (audit H3):

- concession 170 bps
- net revenue 589,800
- deposit **200,532** due 8 Dec
- final receipt **389,268** on 14 Jan

The deposit is returned (code 1, R); charge 300 on 8 Dec. Re-presentment recovery of
10,000 bps on **22 Dec** gives 200,532.

| Day | Movement | Trough | Close | Floor | Gap |
|---|---|---:|---:|---:|---:|
| 5 Dec | − 350,000 | 150,000 | 150,000 | 100,000 | – |
| 8 Dec | deposit removed; − 300 charge | 149,700 | 149,700 | 100,000 | – |
| 10 Dec | − 200,000 | −50,300 | −50,300 | 100,000 | 150,300 |
| 12 Dec | − 50,000 | −100,300 | −100,300 | 100,000 | 200,300 |
| 20 Dec | + 150,000 after outflows | −100,300 | 49,700 | 100,000 | 200,300 |
| 22 Dec | + 200,532 (recovery) | 49,700 | 250,232 | 100,000 | 50,300 |
| 14 Jan | + 389,268 | 250,232 | **639,500** | 100,000 | – |

- **Infeasible**, and the breach is order-caused because the baseline never falls below
  300,000.
- Shortage days: 10 Dec to 22 Dec = **13**. Maximum funding gap **200,300**; lowest
  **−100,300** on 12 Dec.
- Final balance 639,500, which is the plan's 639,800 without the dishonour, minus the
  300 charge. Unrecovered 0.
- Without the dishonour the same plan is feasible (H3), so a bounced deposit alone turns
  the recommended plan into a breach.

### D4: a credit is reversed after the start date

A cheque of **120,000** was credited on 28 Nov, so it is already in the 800,000 opening
balance. It is reversed on **3 Dec** (`cheque_return` outflow 120,000), with a charge of
200 on 3 Dec. No recovery; `remainder = irrecoverable`.

| Day | Candidate trough | Baseline trough | Floor | Gap |
|---|---:|---:|---:|---:|
| 3 Dec | 800,000 − 120,200 = 679,800 | 679,800 | 100,000 | – |
| 5 Dec | 329,800 | 679,800 | 100,000 | – |
| 10 Dec | 129,800 | 479,800 | 100,000 | – |
| 12–19 Dec | **79,800** | 479,800 | 100,000 | 20,200 |
| 20 Dec | 79,800 (close 229,800) | 479,800 (close 629,800) | 100,000 | 20,200 |
| 14 Jan | close 829,800 | – | – | – |

- **Infeasible**: shortage days 12 Dec to 20 Dec = **9**; funding gap **20,200**; lowest
  79,800.
- Final balance **829,800**, which is 800,000 − 120,200 − 350,000 − 200,000 − 50,000 +
  150,000 + 600,000.
- Permanent loss 120,000 (declared); charges 200.
- The baseline never breaches, so the order is correctly judged on its own payments, which
  no longer fit after the reversal.

### D5: an existing stress must not touch the dishonoured target

Use D-base. The downside scenario has an AR delay of 5 days. `ar1` is dishonoured with a
`direct_payment` recovery of 150,000 on **30 Dec**.

- Correct: the target is removed, and the recovery lands on **30 Dec**. Candidate on
  20 Dec: trough and close 200,000. On 30 Dec: close 350,000.
- Wrong, and must not happen: the AR delay moves `ar1` to 25 Dec *and* the recovery adds
  150,000. That double-counts 150,000 from 25 Dec to the horizon end.

### D6: validation cases (each rejected or warned, no numbers produced)

| Input | Expected |
|---|---|
| Recoveries summing to 160,000 on a 150,000 cheque | `E-RECOVERY-EXCEEDS` |
| Recovery dated before the dishonoured receipt | `E-DATE-ORDER` |
| Target is the payroll outflow | `E-INVALID-TARGET` |
| Same target dishonoured twice | `E-DUPLICATE-DISHONOUR` |
| Charge `charge_ref` equals a baseline event's reference | `E-DUPLICATE-CHARGE` |
| Three `re_presentment` recoveries | warning: more than two re-presentments (B7) |
| `re_presentment` recovery for code 6 (payment stopped, N) | warning (B9) |
| `re_presentment` recovery more than six months after `cheque_issue_date` | warning (B8) |
| Dishonour on `order_deposit` for a plan with 0 % deposit | dishonour not applicable to that plan; no event change |

## 8. Edge cases and validation requirements

Every case in 2.8 and D6, plus the following:

- An `amount`-based recovery on an order receipt: reject it, because the receipt amount
  varies by plan.
- `bps_of_target` on a baseline target: allow it, using the same split rule.
- `reversed` mode with a target inside the horizon: the reversal date must be on or after
  the target date. With no target, `reversed_amount` and `reversal_date` are required.
- A recovery or charge on the horizon end, or after it: the horizon is extended to include
  it (subject to the ceiling).
- Zero-amount inputs: rejected (`Positive`).
- Determinism: dishonours are part of the input hash. Generated event ids are
  `"{dishonour.id}:recovery:{k}"`, `"{dishonour.id}:charge:{j}"` and
  `"{dishonour.id}:return"`.
- Inputs without dishonours: the output must be byte-identical to `engine-0.2.1`. The
  existing `check_legacy_equivalence.py` proves this.

## 9. Decisions that need team approval

| # | Decision | Options | Recommendation |
|---|---|---|---|
| U1 | Where a dishonour lives | (a) a known fact in every scenario, from BE-10; (b) a "what if this cheque bounces" stress on downside/severe; (c) both | (c): `EngineInput.known_dishonours` for recorded facts (all scenarios, including the delay scan) and `Stress.dishonours` for named risks |
| U2 | Recoveries on order receipts | bps of the receipt, or absolute amounts | bps (amounts differ per plan) |
| U3 | Order profit when the **order's own** receipt is dishonoured | (a) unchanged, with unrecovered amounts and charges reported separately; (b) reduce `net_profit` | (a) for EN-07, consistent with P-02; revisit with P-02 |
| U4 | `remainder` semantics | required `outstanding` / `irrecoverable`; who may set `irrecoverable` | Required; only an owner or risk role, audited (BE-10) |
| U5 | BACPS/NI Act checks | warnings or blocking errors | Warnings: they describe the legal process, not cash |
| U6 | Support for `reversed` mode in the first release | now or later | Now, because the event shape is simple; BE-10 decides when it is used |
| U7 | New event kinds | `cheque_return`, `cheque_recovery`, `bank_charge` | Add them in `engine-0.3.0` |
| U8 | Charges recovered from the drawer | separate expected inflow, or ignored | Separate inflow (`via = other`), never netted |

## 10. Integration requirements for Pantha's BE-10

BE-10 ("payment and cheque management APIs") produces the facts EN-07 consumes. The engine
needs the following, mapped into the confirmed-input snapshot:

| BE-10 record | Fields the engine needs | Notes |
|---|---|---|
| Cheque | id, linked receivable (baseline event id / `invoice_ref`, or the deal's deposit or final receipt), amount, currency, issue date, presentment date, drawer and drawer bank (not used by the engine) | Amount must equal the linked receipt, or the difference is a review issue |
| Status history | expected → presented → paid / returned (with BACPS reason code 1–29) → re-presented (count ≤ 2) → paid / cancelled; credited-then-reversed with reversal date | Append-only; source documents kept (repository invariant) |
| Bank charge | date, amount, bank-statement reference (`charge_ref`) | Imported once; the engine rejects duplicates |
| Recovery expectation or receipt | date, amount, method, reference (`recovery_ref`), certainty (`assumed` until received, `confirmed` when banked) | Entered by a person, never generated from legal deadlines |
| Write-off | amount, reason, approving user, time | Sets `remainder = irrecoverable`; requires an authorised role |
| Legal notices (optional) | notice date, service method, complaint date | Information only; never used to date cash |

**Snapshot rules for BE-10 [P]:**

1. A cheque that is returned is represented **either** as a dishonour on its original
   receipt **or** by editing baseline events, never both. Recommended: the dishonour, so
   the original receipt and its provenance stay intact.
2. Recording a dishonour makes existing evaluations stale (repository invariant).
3. The BACPS reason-code list comes from Annexure 2 as a versioned reference table, not as
   a free-text field.

Contract files are shared. These fields go through a PR reviewed by Pantha and Samprity.

---

## 11. What is not established

- **Who bears a returned-cheque charge** in Bangladesh, and typical amounts: not found in
  any source read. It is an input.
- **How long recovery takes** after a dishonour: no source gives it. The NI Act deadlines
  are not payment dates.
- **The probability that a cheque bounces:** out of scope. OrderFit uses named scenarios,
  not probabilities (methodology R-11).
- **The current BACPS session times:** the Payment Systems page calls its cut-offs current
  ("at present"), and the operating rules allow rescheduling (B1). The engine does not
  depend on them.

## 12. Decision record and implementation (2026-11-26)

The product owner's decisions of 2026-11-26, checked against section 9:

| # | Status | What is implemented |
|---|---|---|
| U1 | **Decided:** both recorded and what-if | `EngineInput.known_dishonours` applies in every scenario and every delay scan; `Stress.dishonours` applies only in its own scenario |
| U2 | **Implemented per recommendation, not explicitly decided** | Order-receipt recoveries must use `bps_of_target`; baseline targets may use an amount or bps, but not both in one dishonour |
| U3 | **Decided:** base profit unchanged, losses reported separately | `net_profit` and `profit_before_financing` are untouched. Each scenario reports `dishonours[]`: dishonoured, recovered, unrecovered, outstanding receivable, irrecoverable loss and bank charges |
| U4 | **Decided** on the engine side: explicit irrecoverable amounts | `remainder` is required (`outstanding` or `irrecoverable`). **Still open for BE-10:** which role may declare `irrecoverable` |
| U5 | **Partly decided:** deadlines never create recoveries | Implemented as non-blocking warnings (`W-REPRESENTMENT-*`). **Confirm:** warnings rather than blocking errors |
| U6 | **Decided:** both modes | `not_cleared` and `reversed`, including a reversal of a credit already in the opening balance |
| U7 | Implied by U1/U6 | Generated event kinds `cheque_return`, `cheque_recovery`, `bank_charge`. `EventInput.kind` is unchanged, so owners cannot enter these kinds directly. |
| U8 | **Unresolved** | Recovery of a bank charge from the drawer is **not supported**. A recovery always counts against the cheque amount. Nothing is guessed. |

**Version:** the change ships as `engine-0.3.0`. The calculator version changes, and so
does the result shape: `ScenarioMetrics.dishonours` is new and is `null` without
dishonours. For inputs without dishonours:

- the input hash is unchanged
- every financial output is identical to `engine-0.2.1`, checked by
  `backend/tests/engine/check_legacy_equivalence.py`

**Code:**

- `backend/orderfit_mobile/engine/dishonour.py`: transformation, validation, reporting
- `models.py`: `Recovery`, `Charge`, `Dishonour`, `DishonourEffect`
- `stress.py`: target exclusion, then the transformation
- `events.py` and `timeline.py`: both series go through the same transformation
- `horizon.py`: dishonour dates are covered
- `validation.py`: blocks, warnings, aggregate bound
- `analyse.py`: version bump and result mapping

**Fixtures:** `fixtures/dishonour/` (14 files, D1–D6i).

**Integration handoff:** [EN-07 handoff for BE-10](../../appquest/EN-07-BE10-HANDOFF.md).
