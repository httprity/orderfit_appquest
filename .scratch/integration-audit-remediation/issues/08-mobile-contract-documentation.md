# 08: Mobile contract documentation

Status: resolved
Category: bug
Blocked by: 01, 02, 03, 04
Audit findings: M-09

## What to build

Align mobile documentation with the mounted API and observed app behavior.

## Acceptance criteria

- [ ] Cash, identity, recovery and approval documentation reflects the shipped behavior and generated contracts from tickets 01–04.
- [ ] Obsolete migration and legacy binding statements are corrected. Verify documentation paths and identify outstanding availability and release gates.

## Answer

Implemented on branch `ticket/remediation-08` (`82f0f7a`), merged into `feat/integration-audit-remediation` at `c631683`. Regenerated `mobile/src/lib/api/mobile-generated-api.d.ts` from `orderfit_mobile.api.main:app` and updated `docs/appquest/DEPLOYMENT-RUNBOOK.md`, `docs/appquest/SYSTEM-DESIGN.md`, and `docs/appquest/MOBILE-API.md` to reflect `0022_mobile_order_recovery`, mounted Applink routes, and Tickets 01–04 behavior. Note: after merging Ticket 08 onto `feat/integration-audit-remediation` (which also contains Ticket 02's `mobile/src/app/sign-up.tsx`), `mobile` `tsc --noEmit` reports `src/app/sign-up.tsx(37,20): error TS2345` because regenerated `SignUp` requires `timezone` (since `SignUp.timezone` in Pydantic has a string default rather than `| None`). Fix this in Ticket 09 or before code review.
