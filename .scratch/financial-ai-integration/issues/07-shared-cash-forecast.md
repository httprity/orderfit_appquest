# 07: Show the shared cash forecast on Home and Cash

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Home and Cash show a consistent forecast from the same business records and projection used for order assessment.

## Acceptance criteria

- [ ] The scoped API defaults to 30 days and accepts 1–366. Build a revision-consistent projection with existing business rules and use engine simulation.
- [ ] Postings, settled portions and accepted schedules count once. Prove parity for partial settlements, signed corrections, pending and returned cheques, date fallback, overdue movements and cancellations.
- [ ] Show the Normal headline and label stresses separately. Render engine-provided series and reserve metrics. Withheld coverage produces recorded-data-only wording, and conflicts show a blocked state.
- [ ] Refresh after relevant cash or settings changes and clear cached financial results on logout or business change.
