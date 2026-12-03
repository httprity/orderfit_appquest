# 03: Apply business policy to order assessments

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [02: Assess explicit payment terms and typed costs](02-explicit-terms-and-costs.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Authorized users can save advance and reserve limits and see how those limits affect an assessment of their saved order.

## Acceptance criteria

- [ ] Cash Settings persists the advance cap and optional reserve buffer with permissions, audit and revision checks. A null cap means no cap.
- [ ] The confirmed snapshot freezes policy. The engine uses that snapshot consistently, and later policy changes make old results stale.
- [ ] The app shows Downside as the order headline and Normal and Severe separately. Fixed shipped stress assumptions remain in effect.
- [ ] Nahar's 40% advance under fixture policy reports `MAX_ADVANCE`. Downside integration cases establish the headline and eligibility independently of the Normal fixture assertions.
