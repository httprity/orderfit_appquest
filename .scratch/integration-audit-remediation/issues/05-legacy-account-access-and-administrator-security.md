# 05: Legacy account access and administrator security

Status: resolved
Category: bug
Blocked by: None (can start immediately)
Audit findings: L-01, L-03, L-10

## What to build

Protect administrator role changes and complete supported account and invitation journeys.

## Acceptance criteria

- [ ] Legacy administrator role writes use the existing CSRF guard. Authorized requests with valid evidence succeed. Missing and invalid evidence is denied.
- [ ] Password recovery and email verification wire both request and confirmation where enabled and disclose unavailability where disabled.
- [ ] Owners rediscover and manage persisted invitations after reload. Invitees can register through the supported invitation flow when enabled.

## Answer

Implemented on branch `ticket/remediation-05` (`568f0e5`), merged into `feat/integration-audit-remediation` at `a81ef7d`. Updated `PATCH /api/v1/admin/users/{user_id}/role` to enforce `mutation(request)` (`validate_csrf` even when `orderfit_csrf` cookie is absent), wired password recovery (`/auth/forgot-password`, `/auth/reset-password`) and email verification (`settings-screen.tsx`, `/auth/verify-email`) to `/auth/account-access` capabilities, and wired persisted invitation listing/reissue/revocation (`users-screen.tsx`) and invitee registration (`accept-invitation.tsx`). Verified with `backend_legacy` `ruff` + `pytest` (`test_admin_security_rbac.py`: 13 passed) and `web` `npm test` (153 passed) + `npm run typecheck`.
