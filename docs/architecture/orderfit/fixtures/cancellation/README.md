# Order-cancellation reference fixtures (EN-06)

Fourteen hand-calculated cases for `engine-0.4.0` order cancellations. Each file holds the
engine `input` and the `expect`ed figures. The working for every number is in
[EN-06-RESEARCH.md](../../EN-06-RESEARCH.md), section 7. These files are **not** outputs of
the engine; they are what the engine must reproduce. Amounts are integer minor units
(BDT × 100). The starting point is EN-07's D-base without any dishonour.

| Case | What it checks |
|---|---|
| C1 | Full cancellation after the supplier is paid; labour avoided. Cash effect −550,000; unrecovered spend 350,000; profit unchanged |
| C2 | Deposit received, half refunded, labour committed, goods resold. Lowest 288,650 on 15 Dec |
| C3 | Cancelled before the supplier is paid, with a 70,000 supplier cancellation charge |
| C4 | The cancellation causes a 66-day order-caused breach (gap 50,000); a retained 30 % deposit prevents it |
| C5 | Recorded cancellation of an accepted order in the baseline: both series change, the new order is not blamed |
| C6a–C6c, C6e–C6h | Rejected or needs-input: order scope recorded as a fact, unlabelled future cost, avoided on a paid cost, flow before the date, duplicate ref, unknown target, refund above a dishonoured deposit's confirmed recovery |
| C6d | Refund shares above 100 % (model validation error) |
| C6i | Refund equal to a dishonoured deposit's confirmed recovery is allowed |

`backend/tests/engine/test_cancellation.py::test_reference_fixture` runs every file.

Do not regenerate the `expect` blocks from engine output. A change to them needs a new
calculator version and a hand-checked reason.
