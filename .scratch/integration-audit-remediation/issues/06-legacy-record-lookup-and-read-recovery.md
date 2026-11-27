# 06: Legacy record lookup and read recovery

Status: ready-for-agent
Category: bug
Blocked by: None (can start immediately)
Audit findings: L-02, L-05, L-06, L-07, L-08

## What to build

Resolve records beyond the first page and recover transient read failures.

## Acceptance criteria

- [ ] Customer labels and supported Order references resolve through scoped reads beyond the initial collection page.
- [ ] Overview Retry reissues the request. Order review distinguishes permission, readiness and transient failure and exposes retry where appropriate.
- [ ] Authorized users can page through action history beyond the previous limit, with visible continuation and end states.
