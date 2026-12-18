# Mentor fixes

| Requirement | Root cause | Implementation | Verification | Status |
|---|---|---|---|---|
| YAML | CI used incomplete PostgreSQL test selection and omitted a production browser job. Compose and release migration targets were stale. | Pin workflow actions, scope permissions, validate configuration, run the full suite and export web/native bundles. Update Compose and Render targets. | Local actionlint, Compose configuration and yamllint passed. [Test report](TEST_REPORT.md) | Implemented |
| Package locks | SDK patch versions drifted and SVG inherited two vulnerable selector dependencies. | Align Expo, Expo UI and Router. Scope the css-select override to SVG and lock browser-test tooling. | npm audit reported zero advisories, Expo Doctor passed 20 checks, and all platforms exported. | Implemented |
| Over-querying | The register assembled labels from a separate full-directory read and account dependencies repeatedly configured SQL scope. Cash loaded the full ledger. | Join customer labels into order pages, combine scope statements, page cash postings, defer cancellation prerequisites and project stored evaluation series server-side. | Instrumented restricted-role query counts and measured response sizes. [Performance report](PERFORMANCE_REPORT.md) | Implemented for these paths |
| Search | The live app had no server-backed register filters. | Add case-insensitive order, customer and cash posting search, debounced cancellable reads, localized UI and cursor navigation. | PostgreSQL tests and three browser engines checked tenant scoping or live UI search. [Test report](TEST_REPORT.md) | Implemented |
| Forgot password | The mobile Bearer API lacked verification and recovery. | Add verified enrollment, single-use reset, session revocation and a mail adapter. | Disposable PostgreSQL and loopback mailbox coverage. [Test report](TEST_REPORT.md) | Implemented. Hosted sender acceptance pending |

The candidate locks Expo 58.1.4, Expo UI 58.2.0, Expo Router 58.1.1
and React Native Worklets 0.13.3. It adds Playwright 1.66.0 and Expo Doctor
1.21.9 as development dependencies. React Native SVG remains 15.16.0 with
css-select 7.0.0 and css-what 8.1.0. No direct runtime dependency was removed.
The Python lockfile is unchanged after a clean locked installation and audit.
