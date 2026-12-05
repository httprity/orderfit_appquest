# 07: Show the shared cash forecast on Home and Cash

**Status:** resolved

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Home and Cash show a consistent forecast from the same business records and projection used for order assessment.

## Acceptance criteria

- [x] The scoped API defaults to 30 days and accepts 1–366. Build a revision-consistent projection with existing business rules and use engine simulation.
- [x] Postings, settled portions and accepted schedules count once. Prove parity for partial settlements, signed corrections, pending and returned cheques, date fallback, overdue movements and cancellations.
- [x] Show the Normal headline and label stresses separately. Render engine-provided series and reserve metrics. Withheld coverage produces recorded-data-only wording, and conflicts show a blocked state.
- [x] Refresh after relevant cash or settings changes and clear cached financial results on logout or business change.

## Answer

Home and Cash use the same business-scoped forecast. Order review and the forecast share the cash projection and event translation, and the engine supplies the Normal, Downside and Severe series and reserve metrics. Both screens refresh on financial writes and use the existing authenticated cache lifecycle.

The disposable PostgreSQL suite passed 48 tests before the extra assertions. Eight focused PostgreSQL checks then passed, covering forecast bounds and defaults, blocked refunds, partial settlement, signed corrections, date fallback, overdue movements, accepted schedules, and pending or returned cheques. The comparison checks both the daily close and intraday trough. The merged lane passed the OpenAPI contract check, mobile lint and typecheck, and backend Ruff. Installed-device acceptance is tracked in ticket 08.
