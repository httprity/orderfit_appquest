# 04: Deliver SMS alerts and handle STATUS

**What to build:** A Pro subscriber receives an SMS when a confirmed evaluation, reserve breach, or approval requires attention and can text `STATUS` for a generic reply.

**Blocked by:** 02, 03.

**Status:** resolved

**Type:** task

- [x] Queue alerts from persisted events. Send one alert for a confirmed entry into reserve breach, a newly ready evaluation, or a newly reviewable approval bundle. Prefer the breach alert when the same evaluation produces both events.
- [x] Verify stable event deduplication and recheck current entitlement and opt-out before provider handoff. A queued alert is suppressed after cancellation. Uncertain submission remains visible for reconciliation and does not cause a blind resend.
- [x] Use generic SMS wording without business or customer details, order references, balances, or amounts. `STATUS` directs the sender to the signed-in app.
- [x] Verify provider submission and delivery reports as distinct states. Test duplicate and delayed reports, opted-out delivery suppression, and handset-facing messages with the mock and disposable PostgreSQL.

## Evidence

The restricted-runtime integration test in `backend/tests/test_pro_sms.py` uses committed
evaluations and bundles, disposable PostgreSQL, and the validating Applink mock. It covers
breach precedence, stable replay, generic handset text, recipient rejection, timeout recovery,
early and delayed delivery reports, and STOP while an alert is in flight. The queue retains an
uncertain submission for operator reconciliation without retrying it. The STATUS test covers
a repeated command and an opaque reply address.

Ticket 05 owns Limited Production verification, including delivery to a whitelisted handset and
carrier callback redelivery after a temporary storage error.
