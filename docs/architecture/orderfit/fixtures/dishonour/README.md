# Cheque-dishonour reference fixtures (EN-07)

Fourteen hand-calculated cases for `engine-0.3.0` cheque dishonours. Each file holds the
engine `input` and the `expect`ed figures. The working for every number is in
[EN-07-RESEARCH.md](../../EN-07-RESEARCH.md), section 7. These files are **not** outputs of
the engine; they are what the engine must reproduce. All amounts are integer minor units
(BDT × 100).

| Case | What it checks |
|---|---|
| D1 | A recorded baseline cheque is not cleared, with no scheduled recovery. The order is not blamed. The effect is reported in every scenario. |
| D2 | The order's own final receipt is not cleared, with a 66.67 % recovery in bps. Base profit is unchanged; 199,980.00 stays outstanding. |
| D3 | The deposit bounces in a just-feasible 34 % plan and is fully recovered by re-presentment. The breach is order-caused: 13 days, gap 200,300.00. The 0 % plan reports the dishonour as not applicable. |
| D4 | A credit already in the opening balance is reversed, and the remainder is declared irrecoverable. The order becomes infeasible on its own payments. |
| D5 | A what-if dishonour with an AR delay in the same scenario: the target is not also delayed, and the recovery lands on its own date. |
| D6a–D6e, D6i | Data conflicts that block: excess recovery, recovery before the receipt, outflow target, duplicate dishonour, charge already in the baseline, deposit target with no deposit plan |
| D6f–D6h | BACPS / NI Act warnings that never change a figure: more than two re-presentments, a non-re-presentable reason code, re-presentment after six-month validity |

`backend/tests/engine/test_dishonour.py::test_reference_fixture` runs every file.

Do not regenerate the `expect` blocks from engine output. A change to them needs a new
calculator version and a hand-checked reason.
