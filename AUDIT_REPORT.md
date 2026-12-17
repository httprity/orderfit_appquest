# OrderFit production-readiness audit

Baseline `c1d6a57` on `main`. Work is isolated on `codex/production-readiness`.
The release target is the Expo web build and its FastAPI API, with iOS and
Android export compatibility. The checkout uses Expo 58, React Native 0.88.2,
TypeScript 6, TanStack Query 5, Python 3.12, FastAPI 0.162, SQLAlchemy 2.1,
psycopg 3.3, PostgreSQL and Alembic. The default hosted client points to EC2.
Render is an alternate target. The hosted resources were outside this audit.

## Checklist and evidence

| Phase | Evidence |
|---|---|
| Repository discovery and baseline reproduction | Current routes, dependencies, deployment paths and synthetic baseline export checked. The indexed knowledge graph described the retired checkout, so current files supplied the implementation evidence. |
| YAML, dependencies and CI | [Mentor fixes](MENTOR_FIXES_REPORT.md) |
| Authentication and recovery | [Security review](SECURITY_REVIEW.md) and [mobile contract](docs/contracts/mobile-account-recovery-v1.md) |
| Query optimization and search | [Performance report](PERFORMANCE_REPORT.md) |
| Architecture, cleanup and cache | [Architecture review](ARCHITECTURE_REVIEW.md) |
| Defensive review, financial reference and mock carriers | [Security review](SECURITY_REVIEW.md) and [test report](TEST_REPORT.md) |
| Final regression and release controls | [Test report](TEST_REPORT.md) and [release assessment](PRODUCTION_READINESS.md) |

## Tracked findings

These counts cover the material findings recorded here. Severity reflects
impact to an authenticated customer or release, independent of implementation effort.

| ID | Severity | Finding | Disposition |
|---|---|---|---|
| F01 | High | A forgotten password had no verified recovery path. | Implemented with bounded account email delivery and session revocation. Hosted enablement and delivery remain release gates. |
| F02 | High | CI omitted PostgreSQL-dependent suites outside one named module and skipped production browser testing. | Jobs now execute the entire PostgreSQL suite and test the exported web build. |
| F03 | Medium | The SDK lock contained unsupported version drift and three moderate advisory reports through the SVG selector chain. | Updated the SDK patch dependencies and scoped the patched selector version to SVG. |
| F04 | Medium | Orders and Home fetched the full buyer directory to resolve row labels. | The paginated API includes each buyer name. New and edited orders use a bounded buyer picker. |
| F05 | Medium | Orders, buyers and the actual cash register lacked server-side search. Cash reversal eligibility depended on all postings being downloaded. | Added tenant-scoped cursor search and server-projected reversal state. |
| F06 | Medium | Tenant access assembled session, scope and membership with extra SQL statements. | Reduced tenant-request statements while retaining transaction-local scopes and current membership checks. |
| F07 | Medium | Obsolete list requests bypassed their normal timeout when they supplied a cancellation signal. | The same transport now enforces both timeout and caller cancellation. |
| F08 | Medium | Uvicorn access records could contain buyer names or references from search URLs. | Strip query values before formatting access records. The hosting proxy still needs its own privacy controls. |
| F09 | Low | The web export included unused font variants. | Direct subpath imports include the font weights the app uses. |
| F10 | Medium | The detail screen fetched ledger data before it was needed and polling continued following read failures. | Gate ledger reads on the cancellation flow and offer explicit retry on polling errors. |
| F11 | High | The browser stored mobile Bearer credentials in JavaScript-readable storage. | Replaced the web Bearer flow with an HttpOnly `__Host-` cookie, origin validation and CSRF protection while preserving native Bearer auth. Local browser and PostgreSQL verification passed. The live API OpenAPI still exposes Bearer auth only and has no web-session routes, so the fix is not deployed. |
| F12 | High | The release host's Vercel proxy/CSP, EC2 and Neon migration/restore, account mail sender, and Applink provisioning have no current acceptance evidence. | Open. Live API health is available through Caddy, but the known GitHub Pages URL returns 404 and no Vercel deployment URL is configured in this checkout. Local proxy tests pass; deployed-host and provider acceptance remain required. See the [EC2 runbook](docs/deployment/ec2.md). |
| F13 | Medium | Legacy customer and cash endpoints still allow large responses. Full business forecast cost scales with financial history. | Open. The active cash register now uses 25-row cursor pages for obligations and history, but compatibility endpoints remain and forecast cost still scales with financial history. |
| F14 | Medium | Native runtime and the full browser acceptance matrix lack verified coverage. | Open. [Test report](TEST_REPORT.md) lists the exercised flows. |
| F15 | Medium | Some outbound adapters carrying credentials followed redirects. | Carrier, AI, mail and exchange-rate transports now refuse redirects and retain credentials on configured endpoints. |

Fifteen tracked findings. Twelve have code or CI changes. Three remain open.
No critical finding was confirmed in the exercised scope.

| Severity | Found | Fixed in candidate | Open |
|---|---:|---:|---:|
| Critical | 0 | 0 | 0 |
| High | 4 | 3 | 1 |
| Medium | 10 | 8 | 2 |
| Low | 1 | 1 | 0 |

## Production source footprint

| Area | Baseline lines | Candidate lines |
|---|---:|---:|
| Python application | 28,418 | 29,447 |
| Expo source | 18,779 | 19,356 |
| Total | 47,197 | 48,803 |

Counts include physical lines in `backend/orderfit_mobile` and `mobile/src`
and exclude declaration files, migrations, dependencies, tests, lockfiles
and generated exports. Search and recovery increased the total. Within the
changed paths, the app removed full-directory and ledger list consumers,
consolidated buyer selection and reused the same register controls.
