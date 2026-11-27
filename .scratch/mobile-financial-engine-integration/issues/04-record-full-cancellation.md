# 04: Record a full cancellation and update Cash

**What to build:** Let an owner or risk officer record a full cancellation of the remaining customer commitment and see the same result in Cash and the next forecast. Demonstrate this slice without new cancellation flows or pending cheques. The first release also requires tickets 05–07. See the [integration spec](../spec.md).

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

Category: enhancement

- [ ] Record an actual cancellation against an accepted order with the effective date, recording timestamp, actor, and evidence. Preserve original obligations and existing settlement history.
- [ ] Cash and the later evaluation agree that the cancelled outstanding balance is no longer collectible, actual receipts remain accounted for, surviving supplier bills are payable, and avoided costs leave the forecast. Normal settlement cannot allocate against the extinguished balance.
- [ ] Demonstrate an overdue unpaid receivable. The cancellation must not infer a receipt or a refundable amount from its passed due date.
- [ ] Verify authorized and unauthorized requests, stale requests, safe retry, and a competing settlement under the existing business transaction rules. Invalidate affected reviews and action eligibility when the cancellation changes the forecast.
- [ ] Exercise the app and verify the later persisted forecast through the mobile API and disposable PostgreSQL.
