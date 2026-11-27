# OrderFit integration audit remediation

Status: ready-for-agent

Audit baseline: `main` at `6f0655f`, reviewed 27 November 2026. Recheck findings against the implementation checkout before editing. Implementation requires the user's separate go-ahead.

## Problem Statement

The standalone mobile app can save orders and display persisted decisions, but it can count cash before it moves, lose track of successful writes or interrupted evaluations, and leave prepared bundles inaccessible to approvers. Multi-business sign-in and offline sign-out also fail in ordinary use. In the legacy web app, account and order workflows have broken connections, the administrator write guard is incomplete, and the build and test gates report failures.

## Solution

Deliver one coordinated remediation of the existing mobile and legacy workflows. Make cash and approval evidence reliable, recover work after disconnection or restart, repair supported legacy journeys, and record a disposition for every audit finding. Track new live product capabilities and provider rollout as separate milestones.

## User Stories

1. As a bookkeeper, I want actual cash to reflect movements through today so that future expectations cannot settle an obligation early.
2. As a bookkeeper, I want settlement adjustments dated on or after the original posting so that the ledger stays chronological.
3. As a bookkeeper, I want previously recorded future actuals surfaced for review so that principal and cash can be reconciled together.
4. As a cash operator, I want clear date and cheque-fee errors so that I can correct an entry before resubmitting it.
5. As an order reviewer, I want the first reserve shortfall and first order-caused breach labeled separately so that I can distinguish an existing problem from the order's impact.
6. As a bookkeeper, I want a shareable saved-evaluation summary with its currency and timestamp so that I can identify the evidence I received.
7. As a signup user, I want invalid business names rejected clearly so that I can correct my input.
8. As a signup user, I want the app to request only information it uses so that I understand what registration saves.
9. As an operator, I want signup traffic limited before hashing so that signup cannot monopolize authentication capacity.
10. As a member of multiple businesses, I want to choose from my authorized memberships so that I can open the correct workspace.
11. As a mobile user, I want to sign out offline so that someone with my device cannot open protected screens.
12. As an order preparer, I want to recover an edit or reopen receipt after a lost response so that the change is applied once.
13. As an order preparer, I want a clear conflict when a queued change has become stale so that I can review the current Order.
14. As an order reviewer, I want an interrupted evaluation to resume after a restart so that I can retrieve the result from the Order.
15. As an order reviewer, I want retries to preserve the original confirmation receipt so that dates and evidence remain stable.
16. As an order reviewer, I want older results preserved as history so that an interrupted evaluation cannot replace the current decision.
17. As a commercial lead, I want a prepared bundle to appear on the Order so that an authorized approver can find it later.
18. As an approver, I want to review the exact saved bundle and complete step-up so that I can approve the intended sandbox action.
19. As an authorized reviewer, I want to recover the sandbox receipt from the Order so that I can verify the recorded outcome after reopening the app.
20. As a platform administrator, I want role edits protected by the existing CSRF rules so that a forged browser request cannot change roles.
21. As a legacy order reviewer, I want customer labels and supported Order references resolved beyond the first page so that I can identify the correct records.
22. As a legacy user, I want Overview Retry to reload and review errors to offer recovery so that temporary failures do not hide evidence.
23. As a legacy owner, I want persisted invitations available after reload so that I can manage them using the actions the API supports.
24. As an invitee or account holder, I want supported invitation registration, recovery, and email verification journeys so that I can access my account when those capabilities are enabled.
25. As a legacy visitor, I want subscription confirmation only after a real subscription so that I know whether my request was saved.
26. As an authorized legacy reviewer, I want to page through action history so that I can reach records beyond the initial display limit.
27. As a release owner, I want a passing build, meaningful test checks, and explicit evidence limits so that I can assess readiness against the exact revision.

## Implementation Decisions

- Use the API's existing Bangladesh business calendar for actual cash. Accept actual dates through today on settlement, standalone cash, cheque movements and fees, and linked adjustments wherever those paths record cash. Preserve expected-date forecasting and use typed field errors. Match the cash forms to server constraints.
- Treat settlement corrections as dated adjustments. Keep immutable posting links and evidence, require the adjustment date to be on or after the original and through business today, and apply principal and cash changes consistently. Surface existing future actuals for review without automatically deleting, reclassifying, or backdating them.
- Preserve the distinction between reserve shortfall and order-caused breach in the API and UI. Build bookkeeper sharing from the persisted evaluation using its timestamp and currency, with explicit user action and only the summary fields needed for sharing.
- Reuse persisted admission for signup with separate signup counters, per-source limits and a service-wide ceiling. Admit before hashing, count failed attempts, preserve generic duplicate-account responses, and reject database-invalid business names at the API boundary. Remove misleading unused signup inputs from the UI and document any retained compatibility fields.
- Use the existing CSRF guard for legacy administrator role writes. Preserve authorization and require CSRF validation even if the CSRF cookie is absent.
- Build mobile business selection from server-returned memberships. Enter the sole membership automatically. Require explicit selection for multiple memberships, clearing cached data and navigation state at business boundaries. Local sign-out clears credentials and protected data immediately. Report server revocation separately and prevent late work from restoring a signed-out session.
- Persist versioned Order command identity before transmission, including exact payload, operation, user and business scope. Apply successful edit and reopen receipts atomically with the write. For authorized exact replays, return the original receipt before applying current-version checks. Reject key reuse for a changed command and surface a stale-version conflict for a new command. Resume or reconcile only within the original authorized scope. Normalize confirmation receipt timestamps to UTC on initial and replay paths.
- Use the mobile PostgreSQL operation store for durable evaluation. Bind an operation to its confirmed snapshot and permit recovery by Order. Claim via expiring leases, verify claim ownership when finalizing, bound retries and expose terminal operational failures. Preserve historical results and prevent stale inputs from replacing the current verdict. Keep financial calculations in the existing deterministic engine.
- Expose authorized Order-scoped bundle and receipt discovery. Allow the commercial lead to prepare and the authorized approver to review the exact persisted revision, complete step-up and approve within the sandbox. Show historical evidence to permitted roles and disable approval on superseded bundles.
- Fix legacy customer and Order resolution with scoped reads or existing authoritative read models. Preserve authorization and stable identifiers across pagination. Make action-history continuation visible. Wire account access and invitation screens to capability-gated API flows and retain the unavailable state when disabled. Make Overview retry fetch again and distinguish review permission, readiness and transient failure. Remove the newsletter false success until a persistence contract exists.
- Sync stale mobile migration documentation with the mounted contract. Repair the legacy test's absent-file assumption while preserving its meaningful assertions. Review and update the affected framework dependency and lockfile, then verify production build and proxy behavior. Do not suppress the advisory gate to pass a build.

## Testing Decisions

- Use the existing authenticated API and disposable PostgreSQL test seam for ledger, admission, sessions, Order commands, operations and bundle behavior. Verify Bangladesh midnight, today and tomorrow, predecessor chronology, immutable evidence, duplicate replay and changed payload, concurrent claims, lost responses, stale results, and cross-business or cross-role denials. Exercise an original confirmation and exact replay with a non-UTC database session.
- Use existing client checks and browser journeys for cash form errors, differing verdict dates, saved sharing, membership switching, offline sign-out, recovery after reopening, approver handoff across accounts, and legacy screens. Test the legacy role-write guard through its public handler using authorized requests with valid, absent, and invalid CSRF evidence. Exercise paginated data and enabled and disabled account capabilities.
- Run relevant generated-contract, lint, type, test and production build checks. Verify legacy proxy, cookies and headers after the dependency change. Record the exact revision, migration level and results in the relevant AppQuest tracker entries through the repository script when work starts or meets its acceptance criteria.
- Close fixes on their own passing checks. Record whether Docker, native app, hosted or provider checks ran and keep their release gates open until exercised. Reassess the audit's environment-dependent observations using the documented test setup where available.

## Out of Scope

- Live Overview and portfolio cash forecast as new product capabilities.
- Expanded fitting, negotiation and reply workflows, new operational registers, and live financing and supplier-extension catalogues.
- Applink provider rollout, pricing, charges, callbacks and reconciliation, legacy streaming implementation, and new newsletter infrastructure.
- Historical cash restatement or automatic repair of existing ledger records, real commercial dispatch, and production deployment.

## Further Notes

| Disposition | Audit IDs |
| --- | --- |
| Mobile money and verdict remediation | B-08, B-09, M-10, R-02, M-06 |
| Mobile identity and signup remediation | B-01, B-03, B-06, M-03, M-04 |
| Mobile recovery, handoff and contract remediation | B-05, M-05, M-08, R-01, M-09 |
| Legacy workflows, security and release tooling remediation | L-01, L-02, L-03, L-04, L-05, L-06, L-07, L-08, L-10, R-03, R-05 |
| Separate milestones or later capabilities | M-01, M-02, M-07, B-07, L-09 |

The audit's counts describe the baseline evidence. Each final disposition should cite the implemented change, distinguish verified behavior from an outstanding gate, and identify deferred capability work explicitly.
