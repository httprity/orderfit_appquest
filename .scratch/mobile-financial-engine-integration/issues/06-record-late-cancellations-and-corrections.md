# 06: Record late cancellations and preserve corrections

**What to build:** Let owners and risk officers record a cancellation after its effective date and correct recorded terms while keeping the audit trail and historical cash intact. See the [integration spec](../spec.md).

**Blocked by:** [05: Forecast and settle cancellation cash flows](05-settle-cancellation-cash-flows.md).

**Status:** claimed

Category: enhancement

- [ ] Accept late recording with distinct effective and recording dates. Through the app and mobile API, record a cancellation whose effective date precedes the opening balance cutoff.
- [x] Use reconciled pre-cutoff settlements for historical cash and keep surviving forecast balances. Verify through disposable PostgreSQL that reconciled cash is counted once and unresolved evidence requires review before a new verdict.
- [ ] Record a correction with a reason as a new revision. Preserve prior revisions and actual cash history. Require fresh confirmation for affected evaluations and check the result in the app.
- [x] Reject a correction that conflicts with recorded cash, such as lowering a refund below the amount already paid. Verify stale and retried corrections and consistency with linked settlement and cheque evidence where present.


## Answer

Ticket 06 is integrated with the cheque reconciliation changes. Migration 0026
adds correction lineage after the existing 0025 cheque migration. The restricted-role
PostgreSQL API tests cover late recording before the opening cutoff, required cash
reconciliation, preserved revisions, stale and idempotent corrections, cash conflicts,
and source-flow allocation. The mobile implementation passes TypeScript and Expo
lint. Interactive acceptance of late recording and correction through the mobile
screens remains open.
