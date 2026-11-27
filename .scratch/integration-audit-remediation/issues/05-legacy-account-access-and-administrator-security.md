# 05: Legacy account access and administrator security

Status: ready-for-agent
Category: bug
Blocked by: None (can start immediately)
Audit findings: L-01, L-03, L-10

## What to build

Protect administrator role changes and complete supported account and invitation journeys.

## Acceptance criteria

- [ ] Legacy administrator role writes use the existing CSRF guard. Authorized requests with valid evidence succeed. Missing and invalid evidence is denied.
- [ ] Password recovery and email verification wire both request and confirmation where enabled and disclose unavailability where disabled.
- [ ] Owners rediscover and manage persisted invitations after reload. Invitees can register through the supported invitation flow when enabled.
