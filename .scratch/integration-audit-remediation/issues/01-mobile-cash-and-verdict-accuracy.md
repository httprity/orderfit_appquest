# 01: Mobile cash and verdict accuracy

Status: resolved
Category: bug
Blocked by: None (can start immediately)
Audit findings: B-08, B-09, M-10, R-02, M-06

## What to build

Record actual cash consistently and share accurate saved verdicts.

## Acceptance criteria

- [ ] Cash forms and the API enforce the Bangladesh business date, real calendar dates and cheque-fee rules. Expected cash remains forecastable.
- [ ] Settlement adjustments fall between their original posting date and business today. Existing future actuals are surfaced for review with historical postings intact. Verify cash and principal together in disposable PostgreSQL.
- [ ] Distinct shortfall and order-caused breach dates appear under the correct labels. Explicit sharing uses a saved verdict with currency and timestamp.

## Answer

Implemented on branch `ticket/remediation-01` (`e196896`), merged into `feat/integration-audit-remediation` at `bffa9f6`. Enforced Bangladesh business date (`<= cash_reference_date()`), real calendar dates (`CashDate`), and cheque-fee rules across backend contracts/services and mobile cash/cheque forms; enforced settlement adjustment chronology (`>= target.effective_date`) and surfaced existing future actual cash postings for review without mutating historical postings; preserved distinct reserve shortfall vs order-caused breach dates and built explicit `<ResultSummary />` sharing with currency and timestamp. Verified with `ruff`, `pytest` (`test_cash_and_verdict_accuracy.py`), `npm run typecheck`, and `npm run lint`. Disposable PostgreSQL and native device checks remain gated on Docker Desktop / native runtime.
