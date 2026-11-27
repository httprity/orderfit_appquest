# Integration audit disposition

Audit baseline: `6f0655f`. Implementation branch: `feat/integration-audit-remediation`.

The ticket links identify the implementation and original evidence. Combined verification is recorded in [ticket 09](issues/09-combined-verification-and-audit-disposition.md).

| Finding | Disposition | Evidence and remaining acceptance |
| --- | --- | --- |
| B-08 | Actual cash dates bounded by Bangladesh business today | [01](issues/01-mobile-cash-and-verdict-accuracy.md). Ledger/API checks and the native cash form gate. |
| B-09 | Settlement corrections use dated linked adjustments and preserve prior postings | [01](issues/01-mobile-cash-and-verdict-accuracy.md). Ledger integration and principal reconciliation. |
| M-10 | Cash forms validate dates and cheque-fee errors | [01](issues/01-mobile-cash-and-verdict-accuracy.md). Installed-device entry remains open. |
| R-02 | Existing future actuals surface for review with history preserved | [01](issues/01-mobile-cash-and-verdict-accuracy.md). Historical restatement is outside scope. |
| M-06 | Separate verdict dates and explicit sharing from the saved result | [01](issues/01-mobile-cash-and-verdict-accuracy.md). Installed-device share sheet remains open. |
| B-01 | Signup rejects business names that violate the API constraints | [02](issues/02-mobile-signup-and-session-lifecycle.md). Identity API checks. |
| B-03 | Signup admission uses separate source and service budgets before password hashing | [02](issues/02-mobile-signup-and-session-lifecycle.md). Identity and PostgreSQL checks. |
| B-06 | Signup keeps generic duplicate-account responses and documents compatibility fields | [02](issues/02-mobile-signup-and-session-lifecycle.md). Identity API checks. |
| M-03 | Membership selection uses server-authorized businesses | [02](issues/02-mobile-signup-and-session-lifecycle.md). Session checks and native navigation gate. |
| M-04 | Local sign-out and remote revocation have distinct outcomes | [02](issues/02-mobile-signup-and-session-lifecycle.md). Session checks include delayed operations. Installed offline sign-out remains open. |
| M-05 | Recover saved edit and reopen commands by replaying the original payload and key | [03](issues/03-order-write-and-evaluation-recovery.md). Native restart gate remains open. Expo Web keeps pending financial drafts in memory for the active page. |
| B-05 | Order mutations return exact receipt replays and report stale commands and key conflicts | [03](issues/03-order-write-and-evaluation-recovery.md). API and database checks. |
| R-01 | Confirmation timestamps are serialized in UTC and durable evaluations can resume | [03](issues/03-order-write-and-evaluation-recovery.md). Database checks cover snapshot and lease behavior. Native restart remains open. |
| M-08 | Authorized reviewers rediscover saved bundles and sandbox receipts through the Order | [04](issues/04-approver-handoff-and-receipt-discovery.md). API and client checks. Installed cross-account handoff remains open. |
| M-09 | Mobile migration, routes, and generated contract documented | [08](issues/08-mobile-contract-documentation.md). Contract checks in ticket 09. |
| L-01 | Administrator role writes require the existing CSRF guard | [05](issues/05-legacy-account-access-and-administrator-security.md). Authorized handler checks. |
| L-02 | Customer and Order reference lookups use scoped reads | [06](issues/06-legacy-record-lookup-and-read-recovery.md). Pagination checks include exact and ambiguous references. |
| L-03 | Account recovery and verification use capability-gated endpoints | [05](issues/05-legacy-account-access-and-administrator-security.md). Full-stack browser and provider acceptance remain open. |
| L-04 | Newsletter section reports current availability | [07](issues/07-legacy-public-form-and-release-checks.md). Web unit checks. |
| L-05 | Overview Retry issues another read | [06](issues/06-legacy-record-lookup-and-read-recovery.md). Full-stack browser gate remains open. |
| L-06 | Review errors distinguish permission, readiness, and transient failures | [06](issues/06-legacy-record-lookup-and-read-recovery.md). Error classification checks. |
| L-07 | Legacy record lookup follows continuation and preserves scoped Order identity | [06](issues/06-legacy-record-lookup-and-read-recovery.md). Backend and frontend lookup checks. |
| L-08 | Action history exposes continuation beyond the initial page | [06](issues/06-legacy-record-lookup-and-read-recovery.md). Paging checks and full-stack browser gate. |
| L-10 | Owners can rediscover persisted invitations and invitees can register when enabled | [05](issues/05-legacy-account-access-and-administrator-security.md). Full-stack browser and provider acceptance remain open. |
| R-03 | Legacy workflow-file assertion handles the current checkout layout | [07](issues/07-legacy-public-form-and-release-checks.md). Web unit checks. |
| R-05 | Framework dependency and lockfile updated | [07](issues/07-legacy-public-form-and-release-checks.md). See ticket 09 for current production and advisory results. |
| M-01 | Deferred | Live Overview and portfolio forecasting remain separate product work. |
| M-02 | Deferred | Expanded fitting, negotiation, and reply workflows remain separate product work. |
| M-07 | Deferred | Expanded registers and live financing or supplier-extension capabilities remain separate product work. |
| B-07 | Deferred | Applink provider rollout and reconciliation remain separate release work. |
| L-09 | Deferred | Legacy streaming remains separate product work. |
