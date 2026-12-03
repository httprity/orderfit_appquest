# 02: Assess explicit payment terms and typed costs

**Status:** resolved

**Category:** enhancement

**Blocked by:** [01: Confirm records coverage and show withheld assessments](01-records-coverage.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Users can enter payment dates and typed costs, including when revisiting a legacy draft. After confirmation, the result shows the assessment of those exact saved terms.

## Acceptance criteria

- [x] Order entry and API accept amount or basis points for advance, a date for a positive advance, and a remaining date for a positive balance. Use BDT minor-unit strings on the wire and reject conflicting inputs and invalid dates.
- [x] Costs have stable unique IDs and supported kinds. Required lines cannot disappear into zero. A confirmed unknown cost returns a withheld summary with a missing-cost finding. Explicit zero creates no movement.
- [x] Explicit terms reach the engine without implicit discount or a fixed advance lead. The backend persists the engine summary and the app renders saved-plan results separately from suggestions.
- [x] The order list uses a compact applicable summary status. Historical reads and exact retries still work, and previous accepted orders keep their recorded obligations. A legacy draft prefill remains subject to review.
- [x] Exercise invalid inputs, legacy coexistence, snapshot version changes and the v1 what-if contract. Keep Normal engine fixture figures.

## Answer

Saved explicit customer advances, remaining dates and typed costs on mobile drafts and
confirmed snapshots. The engine evaluates the saved plan without an implicit discount or
fixed advance lead. The app shows the saved-plan assessment and an order-list status.
Legacy draft edits prefill values for review. Historical evaluations and retries retain
their original inputs. Acceptance of the explicit schedule is handled in ticket 04.

Disposable PostgreSQL passed five focused cases covering legacy list behavior, explicit
edits and exact retries, unknown and zero costs, snapshot changes, stored summaries, the
v1 what-if contract and Normal OF-01 figures. Backend Ruff passed. Installed-mobile and
hosted checks remain coordinated release gates.
