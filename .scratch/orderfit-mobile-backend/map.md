# Standalone mobile backend

## Notes

- The [spec](spec.md) and numbered tickets govern the integration branch `backend/integration-mobile`.
- The [AppQuest tracker](../../docs/appquest/tasks.json) records separate assignment acceptance and evidence.

## Decisions so far

- The integration baseline `d37f331` passed 21 HTTP integration tests against disposable PostgreSQL with the restricted runtime role. The backend's ordinary suite passed 168 tests, and mobile lint and typecheck passed.
- The [standalone acceptance checklist](issues/17-verify-standalone-release-on-android-and-ios.md) records the Android and iOS release procedure. Local Expo exports produced both JavaScript bundles. Device acceptance requires the installed release to exercise the synthetic journey on each platform.
- [Cheque handling](issues/09-track-cheque-clearance-and-dishonour.md) merged at `c2bd060f`. The disposable PostgreSQL, OpenAPI and EN-07 suite passed 66 tests.
- [Standalone cash entries](issues/11-record-and-correct-standalone-cash-events.md) resolved and merged at `0507fa2a`. The local Cash screen showed persisted cheque history, residual principal, actual cash and a dated reversal after reload.
- [Opening balance reconciliation](issues/12-reconcile-replacement-opening-balance.md) resolved. Expo Web saved an included partial receipt and displayed the remaining principal. Disposable PostgreSQL verified no double count in the engine series.
- [Overdue obligations](issues/13-handle-overdue-receivables-and-payables.md) resolved. The forecast uses the Bangladesh business calendar for backdated Orders, persists its reference date, and triggers fresh review when scheduled cash dates pass. The full suite passed 196 tests with disposable PostgreSQL.

## Fog

- Cheque frontend signoff remains open. The Android and iOS runs have been deferred.
