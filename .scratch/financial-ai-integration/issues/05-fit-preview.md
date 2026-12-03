# 05: Preview revised terms with Fit

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Users can compare exact term changes and find the minimum advance using a current confirmed order. They can take a supported proposal to order edit for review.

## Acceptance criteria

- [ ] Support preview and minimum-advance modes through the live order screen, with the frozen policy, saved and proposed summaries, per-scenario comparisons and notices.
- [ ] Enforce current confirmed context, existing what-if roles, tenant scope and freshness before and after computation. Return actionable 422 errors for invalid inputs and 409 for stale context.
- [ ] Hypothetical financing is preview-only. Recommendation search and unsupported mock levers are unavailable.
- [ ] Using a proposal requires explicit edit, save, confirmation and reevaluation. Verify fixture parity through the API and a Downside scenario case.
