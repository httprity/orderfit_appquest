# 07: Legacy public form and release checks

Status: ready-for-agent
Category: bug
Blocked by: None (can start immediately)
Audit findings: L-04, R-03, R-05

## What to build

Remove unsupported newsletter success and restore legacy web release checks.

## Acceptance criteria

- [ ] The public form no longer reports an unsaved subscription.
- [ ] Repair the absent-workflow-file test while preserving meaningful assertions.
- [ ] Update the affected framework and lockfile. Verify the production build, proxy, cookies and headers without suppressing the advisory gate.
