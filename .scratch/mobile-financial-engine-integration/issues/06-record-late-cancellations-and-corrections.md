# 06: Record late cancellations and preserve corrections

**What to build:** Let owners and risk officers record a cancellation after its effective date and correct recorded terms while keeping the audit trail and historical cash intact. See the [integration spec](../spec.md).

**Blocked by:** [05: Forecast and settle cancellation cash flows](05-settle-cancellation-cash-flows.md).

**Status:** ready-for-agent

Category: enhancement

- [ ] Accept late recording with distinct effective and recording dates. Through the app and mobile API, record a cancellation whose effective date precedes the opening balance cutoff.
- [ ] Use reconciled pre-cutoff settlements for historical cash and keep surviving forecast balances. Verify through disposable PostgreSQL that reconciled cash is counted once and unresolved evidence requires review before a new verdict.
- [ ] Record a correction with a reason as a new revision. Preserve prior revisions and actual cash history. Require fresh confirmation for affected evaluations and check the result in the app.
- [ ] Reject a correction that conflicts with recorded cash, such as lowering a refund below the amount already paid. Verify stale and retried corrections and consistency with linked settlement and cheque evidence where present.
