# 04: Accept saved terms into the cash ledger

**Status:** resolved

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

An owner or risk officer can accept the exact saved terms of a fresh, eligible assessment and see the resulting obligations in Cash.

## Acceptance criteria

- [x] Require explicit saved terms, an applicable final stored summary, and an eligible saved plan. Check evaluation, snapshot, version, revision and forecast freshness, and return the documented stale or ineligible error.
- [x] Record one obligation per positive supported saved Normal schedule line with traceable identity and the existing accepted-order source classification. Preserve contractual dates even when Downside models collection delays.
- [x] Prior payments require resolution before acceptance. Neither an unallocated posting nor a past date establishes payment against an order line. Hypothetical or unsupported schedule rows cannot create obligations.
- [x] The receipt, transition, obligations and audit record commit atomically. Preserve lock ordering, historical receipts and exact retry behavior. Unaccepted legacy orders require explicit terms, reconfirmation and a fresh evaluation at cutover.
- [x] Disposable PostgreSQL checks prove concurrent acceptance and retry safety, rollback on partial failure, later evaluation invalidation, and one baseline movement per outstanding line. Exercise settlement, correction and cancellation on a multi-flow order.

## Answer

Commits `e343691` and `00bf195` make the current stored assessment and its eligible saved plan authoritative for acceptance. Each positive contractual Normal schedule line creates an accepted-order Cash obligation with its own identity. Corrected obligations preserve that identity and remain attached to the accepted order for settlement, forecasting, and cancellation. The mobile action is available for explicit saved terms with an eligible final assessment.

After integrating the shared forecast, six focused disposable PostgreSQL acceptance and cutover tests and eight shared-forecast PostgreSQL tests passed. The multi-flow test verifies concurrent acceptance, receipt recovery, rollback after an injected audit failure, competing evaluation invalidation, the baseline, partial settlement, correction, and cancellation. The acceptance lane passed backend Ruff, mobile lint, and mobile typecheck before the forecast merge. Installed mobile and hosted checks are tracked in ticket 08.
