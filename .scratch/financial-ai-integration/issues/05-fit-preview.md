# 05: Preview revised terms with Fit

**Status:** resolved

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Users can compare exact term changes and find the minimum advance using a current confirmed order. They can take a supported proposal to order edit for review.

## Acceptance criteria

- [x] Support preview and minimum-advance modes through the live order screen, with the frozen policy, saved and proposed summaries, per-scenario comparisons and notices.
- [x] Enforce current confirmed context, existing what-if roles, tenant scope and freshness before and after computation. Return actionable 422 errors for invalid inputs and 409 for stale context.
- [x] Hypothetical financing is preview-only. Recommendation search and unsupported mock levers are unavailable.
- [x] Using a proposal requires explicit edit, save, confirmation and reevaluation. Verify fixture parity through the API and a Downside scenario case.

## Answer

Commit `b91e432` adds exact term previews and minimum-advance search on confirmed orders, with frozen policy and before-and-after scenario comparisons. The API enforces tenant scope, roles and revision freshness. Hypothetical financing stays in the preview. Applying a supported proposal opens order edit for explicit save, reconfirmation and reevaluation.

Recorded verification passed 36 OpenAPI, engine and v1 compatibility checks, three disposable PostgreSQL checks covering policy defaults and v1 behavior, mobile lint and mobile typecheck. Installed-app and hosted acceptance are tracked in ticket 08.
