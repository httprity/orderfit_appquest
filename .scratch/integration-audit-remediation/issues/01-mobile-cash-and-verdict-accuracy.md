# 01: Mobile cash and verdict accuracy

Status: ready-for-agent
Category: bug
Blocked by: None (can start immediately)
Audit findings: B-08, B-09, M-10, R-02, M-06

## What to build

Record actual cash consistently and share accurate saved verdicts.

## Acceptance criteria

- [ ] Cash forms and the API enforce the Bangladesh business date, real calendar dates and cheque-fee rules. Expected cash remains forecastable.
- [ ] Settlement adjustments fall between their original posting date and business today. Existing future actuals are surfaced for review with historical postings intact. Verify cash and principal together in disposable PostgreSQL.
- [ ] Distinct shortfall and order-caused breach dates appear under the correct labels. Explicit sharing uses a saved verdict with currency and timestamp.
