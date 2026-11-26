# 17: Verify the standalone release on Android and iOS

**What to build:** Demonstrate the agreed mobile release on Android and iOS against the local standalone API and disposable PostgreSQL using synthetic data.

**Blocked by:** 02, 06, 09, 10, 12, 13, 14, 15, 16

**Status:** ready-for-agent

- [ ] On each platform, verify account and cash setup, Order creation and correction, confirmation, persisted evaluation, comparison of counter-terms, safe acceptance, and sandbox approval and dispatch. Exercise the separate eligible paths for acceptance and sandbox proposals.
- [ ] Verify that accepted cash flows affect the next evaluation. Demonstrate partial settlement, overdue handling, cheque clearance and dishonour, corrections and opening-balance reconciliation.
- [ ] Exercise interruption and reopen recovery for the saved Order, evaluation, acceptance and sandbox dispatch receipt. Check denied writes and visible unavailable features in release mode.
- [ ] Record platform, build, environment, steps and sanitized evidence. Confirm the deployment runbook and Applink contract are ready. Hosted acceptance and provider calls follow this gate.
