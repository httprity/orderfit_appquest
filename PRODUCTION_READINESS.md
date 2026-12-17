# Production readiness

**NOT READY FOR PRODUCTION**

Scores use the same evidence scale for each area. **0** means the release gate
is absent, **1** means implementation or review evidence, **2** means repeatable
local verification, and **3** means acceptance on the intended runtime.
Any unresolved high-severity release gate or unverified mandatory hosted
control blocks production regardless of the aggregate.

| Area | Score | Evidence or remaining gate |
|---|---:|---|
| Architecture | 2 | Current mobile contracts, restricted persistence and preserved engine boundary. |
| Code quality | 2 | Backend lint, Expo lint and type checks. |
| Security | 2 | Disposable PostgreSQL and real-browser checks cover HttpOnly cookie sessions, origin rejection, CSRF-protected writes, refresh and revocation. Hosted proxy, cookie and CSP acceptance remain open. |
| Database | 2 | Disposable migrations and restricted-role regressions. Hosted restore and migration rehearsal remain open. |
| Performance | 2 | Before/after SQL, response size, latency and export measurements. Hosted and concurrent capacity remain open. |
| Caching | 2 | Scoped cache keys and browser search race tests. Financial invalidation remains a release invariant. |
| Frontend | 2 | Production bundles and browser regression test coverage. Native device acceptance remains open. |
| Backend | 2 | Local PostgreSQL-backed API checks and mock carrier. |
| Testing | 2 | Repeatable local representative coverage. Full browser workflow matrix remains open. |
| DevOps | 2 | Local workflow syntax and Compose configuration checks. Hosted CI, rollout and rollback still need execution. |
| Maintainability | 2 | Shared register behavior, explicit contracts, and local verification commands. |

Release prerequisites are candidate CI on the remote runner, an EC2/Neon
migration and restore rehearsal, hosted latency against representative data,
native-device acceptance, and release-host verification of the browser cookie,
proxy and CSP settings. Verify provider configuration before enabling account
email; keep Applink disabled until its separate approval and acceptance gates pass.
[Release and recovery runbook](docs/deployment/ec2.md)
[Test evidence](TEST_REPORT.md)
