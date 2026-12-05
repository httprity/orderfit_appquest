# 03: Apply business policy to order assessments

**Status:** resolved

**Category:** enhancement

**Blocked by:** [02: Assess explicit payment terms and typed costs](02-explicit-terms-and-costs.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Authorized users can save advance and reserve limits and see how those limits affect an assessment of their saved order.

## Acceptance criteria

- [x] Cash Settings persists the advance cap and optional reserve buffer with permissions, audit and revision checks. A null cap means no cap.
- [x] The confirmed snapshot freezes policy. The engine uses that snapshot consistently, and later policy changes make old results stale.
- [x] The app shows Downside as the order headline and Normal and Severe separately. Fixed shipped stress assumptions remain in effect.
- [x] Nahar's 40% advance under fixture policy reports `MAX_ADVANCE`. Downside integration cases establish the headline and eligibility independently of the Normal fixture assertions.

## Answer

Commit `24eec42` adds the advance cap and reserve buffer to versioned Cash Settings, freezes policy in confirmed snapshots, and applies the frozen policy during evaluation. Null leaves the advance uncapped. The mobile order result uses Downside for the headline and labels Normal and Severe separately. Nahar's 40% fixture advance produces `MAX_ADVANCE` under the fixture cap.

Recorded verification passed 11 engine and adapter tests, two disposable PostgreSQL tests using the restricted runtime role, mobile lint and mobile typecheck. Installed-app and hosted acceptance are tracked in ticket 08.
