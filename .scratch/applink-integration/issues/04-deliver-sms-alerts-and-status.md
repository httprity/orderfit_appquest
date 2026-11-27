# 04: Deliver SMS alerts and handle STATUS

**What to build:** A Pro subscriber receives an SMS when a confirmed evaluation, reserve breach, or approval requires attention and can text `STATUS` for a generic reply.

**Blocked by:** 02, 03.

**Status:** ready-for-agent

**Type:** task

- [ ] Queue alerts from persisted events. Send one alert for a confirmed entry into reserve breach, a newly ready evaluation, or a newly reviewable approval bundle. Prefer the breach alert when the same evaluation produces both events.
- [ ] Verify stable event deduplication and recheck current entitlement and opt-out before provider handoff. A queued alert is suppressed after cancellation. Uncertain submission remains visible for reconciliation and does not cause a blind resend.
- [ ] Use generic SMS wording without business or customer details, order references, balances, or amounts. `STATUS` directs the sender to the signed-in app.
- [ ] Verify provider submission and delivery reports as distinct states. Test duplicate and delayed reports, opted-out delivery suppression, and handset-facing messages with the mock and disposable PostgreSQL.
