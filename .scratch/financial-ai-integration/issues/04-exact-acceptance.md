# 04: Accept saved terms into the cash ledger

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

An owner or risk officer can accept the exact saved terms of a fresh, eligible assessment and see the resulting obligations in Cash.

## Acceptance criteria

- [ ] Require explicit saved terms, an applicable final stored summary, and an eligible saved plan. Check evaluation, snapshot, version, revision and forecast freshness, and return the documented stale or ineligible error.
- [ ] Record one obligation per positive supported saved Normal schedule line with traceable identity and the existing accepted-order source classification. Preserve contractual dates even when Downside models collection delays.
- [ ] Prior payments require resolution before acceptance. Neither an unallocated posting nor a past date establishes payment against an order line. Hypothetical or unsupported schedule rows cannot create obligations.
- [ ] The receipt, transition, obligations and audit record commit atomically. Preserve lock ordering, historical receipts and exact retry behavior. Unaccepted legacy orders require explicit terms, reconfirmation and a fresh evaluation at cutover.
- [ ] Disposable PostgreSQL checks prove concurrent acceptance and retry safety, rollback on partial failure, later evaluation invalidation, and one baseline movement per outstanding line. Exercise settlement, correction and cancellation on a multi-flow order.
