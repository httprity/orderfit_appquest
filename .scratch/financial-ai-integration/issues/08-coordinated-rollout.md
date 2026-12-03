# 08: Verify the coordinated API and mobile rollout

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [04: Accept saved terms into the cash ledger](04-exact-acceptance.md), [05: Preview revised terms with Fit](05-fit-preview.md), [06: Ask OrderFit about a confirmed order](06-ask-template.md), [07: Show the shared cash forecast on Home and Cash](07-shared-cash-forecast.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Verify the revised API and mobile flow together, with traceable release evidence from each target environment.

## Acceptance criteria

- [ ] Record backend lint and suite results, mobile lint and typecheck, and disposable PostgreSQL results including a forward migration from older data. Capture actual environment and revision for each result.
- [ ] On an installed app, walk through legacy draft review, a withheld assessment and multi-flow acceptance with persisted readback. Verify scenario labeling, stale recovery, roles, cache clearing, Fit and template Ask.
- [ ] In the authorized hosted test environment, verify migration, client/API compatibility, operation and revision behavior, tenant isolation and persisted acceptance.
- [ ] Use the AppQuest tracker for actual evidence. Record local, PostgreSQL, installed-app and hosted outcomes separately, and flag any unavailable verification. Live-provider evidence has its own ticket.
