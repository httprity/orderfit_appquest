# 09: Combined verification and audit disposition

Status: resolved
Category: enhancement
Blocked by: 01, 02, 03, 04, 05, 06, 07, 08
Audit findings: M-01, M-02, M-07, B-07, L-09

## What to build

Verify the combined remediation and account for the full audit.

## Acceptance criteria

- [x] Record a disposition for all 31 audit findings. Keep the five findings listed on this ticket deferred as separate milestones or later capabilities.
- [x] Run relevant integrated API, disposable PostgreSQL, browser and build checks. Record the exact revision, migration level and unverified native, Docker, hosted and provider gates.
- [x] Update applicable AppQuest progress through the tracker script when the evidence supports it.

## Answer

Verification on 27 November 2026. The combined code and test source is `af58b04106730e747f7ddd9f4870d183e2ae9a8a`; earlier broad sweeps ran during integration and targeted checks covered their subsequent code changes. The [disposition register](../disposition.md) matches all 31 audit IDs in the tickets, including five deferred findings.

The standards and spec reviews led to account-scoped native command storage, explicit exact edit/reopen retries, expiry-aware evaluation recovery, credential-write fencing and stale-401 handling. Cross-order receipt conflicts now roll back the losing transaction and return the documented typed conflict. Legacy reference lookup prefers an exact match and reports ambiguity for case-folded alternatives. Expo Web keeps financial command payloads in memory and drops them on reload or session reset.

| Gate | Observed result |
| --- | --- |
| Mobile backend | Ruff passed. The initial non-Docker sweep passed 383 tests with 35 skips. The post-review Order recovery and mounted OpenAPI checks passed 9 tests. The pinned generator reproduced the checked-in mobile declarations byte for byte. |
| Mobile PostgreSQL | All 32 integration checks passed on a newly initialized loopback PostgreSQL 18.4 cluster. The fixture used a local process adapter for container setup, the checked-in bootstrap SQL, Alembic and the restricted runtime login. Applied head was `0022_mobile_order_recovery`. Coverage includes non-UTC confirmation replay, settlement chronology, evaluation lease recovery, and bundle handoff. |
| Mobile client | Lint, typecheck, command-store, session lifecycle, feature availability and sandbox execution checks passed. |
| Financial reference | All 22 reference fixtures matched and the reference calculator self-test reported zero failures. |
| Legacy backend | Ruff, generated contract export (135 operations) and the source migration head check passed. Head is `0025_admin_read_isolation`. The non-DB sweep passed 593 tests with one skip. The full Docker-backed run could not initialize its PostgreSQL fixture and reported 251 setup errors. |
| Legacy PostgreSQL | All 20 account access and collection continuation checks passed on an isolated loopback PostgreSQL 18 cluster migrated to the declared head. The adapted fixture used restricted API and worker logins. Historical container-based migration suites remain open. |
| Legacy web | Locked Next.js 16.4.6 production build and typecheck passed. All 155 tests passed. Lint completed with 62 warnings and no errors. The npm production advisory scan reported zero vulnerabilities. |
| Browser | Edge exercised the production standalone build against a synthetic loopback upstream. Same-origin proxy, HttpOnly cookie acceptance/forwarding and security headers passed. |
| AppQuest tracker | QA-03 received integration evidence through `scripts/tasks.py`. Its installed-device acceptance remains in progress. The tracker render check passed. |

Docker-backed suites, authenticated full-stack browser journeys, installed Android and iOS runs, hosted acceptance and live provider checks remain open. The Edge smoke used a synthetic upstream and did not exercise authenticated application workflows. Expo Web full-reload edit and reopen recovery remains limited by its in-memory storage. Historical worktrees predate this continuation and were preserved.
