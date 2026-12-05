# 06: Ask OrderFit about a confirmed order

**Status:** resolved

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

The order sheet lets users ask about exact hypothetical changes, resolve ambiguous questions and see the engine-backed answer in template mode.

## Acceptance criteria

- [x] Run both prototype questions in English, Bangla and Banglish. Display supported answers, provenance, notices and follow-up choices.
- [x] Build context only from an authorized current confirmed order with frozen policy. Validate order and versions and the supplied hash, recheck freshness before returning, and discard stale figures after an in-flight change.
- [x] Use existing role and tenant boundaries. An authorized stale or wrong-order context receives a structured rejection. Clear pending clarification and results when context changes.
- [x] Verify the sheet is read-only, with financing and action requests unsupported. Template mode works without provider credentials. Preserve the existing v1 route.


## Answer

The confirmed-order Ask sheet displays the engine-backed answer, provider provenance, notices,
policy warnings and clarification choices. It resets when the account, order, confirmed snapshot,
financial revision or forecast reference date changes. The route shares Fit's authorization and
confirmed-context loader and rechecks the same snapshot before returning results or clarification.
The existing v1 what-if route remains available.

Disposable PostgreSQL API checks exercise both prototype questions in English, Bangla and
Banglish, confirm frozen policy and unchanged order state, and cover permissions, isolation,
wrong-order context, stale revisions and hashes, and unsupported requests. A fake provider test
changes cash settings during interpretation and verifies stale figures and pending clarification
are withheld. Backend Ruff, mobile lint and mobile typecheck passed. Installed-app verification
is tracked in ticket 08 and live-provider acceptance in ticket 09.
