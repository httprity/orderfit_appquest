# 07: Legacy public form and release checks

Status: resolved
Category: bug
Blocked by: None (can start immediately)
Audit findings: L-04, R-03, R-05

## What to build

Remove unsupported newsletter success and restore legacy web release checks.

## Acceptance criteria

- [ ] The public form no longer reports an unsaved subscription.
- [ ] Repair the absent-workflow-file test while preserving meaningful assertions.
- [ ] Update the affected framework and lockfile. Verify the production build, proxy, cookies and headers without suppressing the advisory gate.

## Answer

Implemented on branch `ticket/remediation-07` (`36744ad`), merged into `feat/integration-audit-remediation` at `b35f27c`. Removed fake newsletter subscription success from `web/components/landing/cta-section.tsx` (disclosing unavailability), repaired `web/tests/security-headers.test.mjs` to check `.github/workflows/*.yml` dynamically, and updated `next` and `eslint-config-next` to `16.4.6` with lockfile. Verified `npm audit --omit=dev` (0 vulnerabilities), `npm test` (147 passed), `npm run typecheck`, `npm run lint`, `npm run build`, and standalone server proxy/cookie/security headers.
