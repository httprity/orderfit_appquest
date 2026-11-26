# 17: Verify the standalone release on Android and iOS

**What to build:** Demonstrate the agreed mobile release on Android and iOS against the local standalone API and disposable PostgreSQL using synthetic data.

**Blocked by:** 02, 06, 09, 10, 12, 13, 14, 15, 16

**Status:** ready-for-agent

The Android and iOS device runs are deferred at the requester's direction.

Mobile typecheck and lint passed. Live-mode Expo JavaScript exports succeeded for Android and iOS. Local Expo Web exercised cheque clearance, standalone cash reversal, opening reconciliation and a revised receivable date on a disposable standalone database. Both installed release runs remain pending.

- [ ] On each platform, verify account and cash setup, Order creation and correction, confirmation, persisted evaluation, comparison of counter-terms, safe acceptance, and sandbox approval and dispatch. Exercise the separate eligible paths for acceptance and sandbox proposals.
- [ ] Verify that accepted cash flows affect the next evaluation. Demonstrate partial settlement, overdue handling, cheque clearance and dishonour, corrections and opening-balance reconciliation.
- [ ] Exercise interruption and reopen recovery for the saved Order, evaluation, acceptance and sandbox dispatch receipt. Check denied writes and visible unavailable features in release mode.
- [ ] Record platform, build, environment, steps and sanitized evidence. Confirm the deployment runbook and Applink contract are ready. Hosted acceptance and provider calls follow this gate.

## Device checklist

Run each step independently on Android and iOS. Record the app commit and build ID, OS and device model, API commit and migration head, date, and a pass, fail, or blocked result with sanitized evidence for each step. Use the [standalone runbook](../../../docs/appquest/DEPLOYMENT-RUNBOOK.md) to start the API on a disposable database with synthetic owner and viewer accounts. Install a release-mode build configured for the reachable local API in live data mode.

| Step | Expected result | Android | iOS |
|---|---|---|---|
| Sign in as owner, set up cash and reopen the app | The same business, opening balance and reserve reload from the API | Pending | Pending |
| Save a draft, interrupt connectivity and reopen | The original draft is recoverable and appears once | Pending | Pending |
| Correct the draft, confirm fresh inputs, evaluate and reopen | The current result persists, with the earlier review and evaluation retained as history | Pending | Pending |
| Accept safe original terms in one order, interrupt and reopen | The original acceptance is recoverable and its scheduled flows appear in the next order review | Pending | Pending |
| Compare alternatives in a separate eligible order, preview the exact email, approve with password step-up, then dispatch and reopen | The app recovers one simulated dispatch receipt for the approved content | Pending | Pending |
| Partially settle a receivable, revise an overdue expectation and review an overdue payable | Cash history retains the original terms, displays the residual amount, and review reflects the current forecast | Pending | Pending |
| Deposit and clear one cheque, then record dishonour on another | Pending states leave cash unposted, clearance posts once, and dishonour leaves unpaid principal visible | Pending | Pending |
| Record and correct a standalone cash event, then reconcile a replacement opening balance | The linked history survives reopen, earlier included cash is counted once, and residual obligations carry forward | Pending | Pending |
| Sign in as viewer, exercise denied writes and inspect unavailable release features | Protected writes are denied, and unsupported actions disclose availability | Pending | Pending |

Confirm the [deployment runbook](../../../docs/appquest/DEPLOYMENT-RUNBOOK.md) and the [app-facing Applink contract](../../../docs/appquest/APPLINK-INTEGRATION.md) match the candidate before recording the release result. Keep evidence free of passwords, session tokens and real customer data.
