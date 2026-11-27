# 02: Mobile signup and session lifecycle

Status: ready-for-agent
Category: bug
Blocked by: None (can start immediately)
Audit findings: B-01, B-03, B-06, M-03, M-04

## What to build

Sign up and use the correct business safely, including after connectivity is lost.

## Acceptance criteria

- [ ] Persisted signup-specific per-source and service-wide limits apply before hashing. Failed attempts count and duplicate-account errors remain generic.
- [ ] Database-invalid names produce a typed validation error, and signup stops collecting unused fields in the UI.
- [ ] A sole membership opens automatically. Multiple memberships require authorized selection. Switching clears previous business data and navigation state.
- [ ] Offline sign-out immediately clears local access. Server revocation has a separate outcome and late responses cannot restore the session.
