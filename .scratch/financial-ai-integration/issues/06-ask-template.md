# 06: Ask OrderFit about a confirmed order

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [03: Apply business policy to order assessments](03-business-policy.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

The order sheet lets users ask about exact hypothetical changes, resolve ambiguous questions and see the engine-backed answer in template mode.

## Acceptance criteria

- [ ] Run both prototype questions in English, Bangla and Banglish. Display supported answers, provenance, notices and follow-up choices.
- [ ] Build context only from an authorized current confirmed order with frozen policy. Validate order and versions and the supplied hash, recheck freshness before returning, and discard stale figures after an in-flight change.
- [ ] Use existing role and tenant boundaries. An authorized stale or wrong-order context receives a structured rejection. Clear pending clarification and results when context changes.
- [ ] Verify the sheet is read-only, with financing and action requests unsupported. Template mode works without provider credentials. Preserve the existing v1 route.
