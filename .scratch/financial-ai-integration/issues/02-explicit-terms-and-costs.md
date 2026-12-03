# 02: Assess explicit payment terms and typed costs

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [01: Confirm records coverage and show withheld assessments](01-records-coverage.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Users can enter payment dates and typed costs, including when revisiting a legacy draft. After confirmation, the result shows the assessment of those exact saved terms.

## Acceptance criteria

- [ ] Order entry and API accept amount or basis points for advance, a date for a positive advance, and a remaining date for a positive balance. Use BDT minor-unit strings on the wire and reject conflicting inputs and invalid dates.
- [ ] Costs have stable unique IDs and supported kinds. Required lines cannot disappear into zero. A confirmed unknown cost returns a withheld summary with a missing-cost finding. Explicit zero creates no movement.
- [ ] Explicit terms reach the engine without implicit discount or a fixed advance lead. The backend persists the engine summary and the app renders saved-plan results separately from suggestions.
- [ ] The order list uses a compact applicable summary status. Historical reads and exact retries still work, and previous accepted orders keep their recorded obligations. A legacy draft prefill remains subject to review.
- [ ] Exercise invalid inputs, legacy coexistence, snapshot version changes and the v1 what-if contract. Keep Normal engine fixture figures.
