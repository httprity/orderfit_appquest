# 07: Verify one CaaS purchase in Limited Production

**What to build:** Demonstrate one authorized Banglalink charge for a single evaluation PDF and verify the purchaser can recover the PDF after app restart.

**Blocked by:** 05, 06.

**Status:** ready-for-agent

**Type:** task

- [ ] Before charging, confirm CaaS provisioning for the target application, the approved export price and applicable tax treatment, and an authorized whitelisted number with an active Pro test subscription.
- [ ] Obtain explicit consent to the one-off amount, receive and verify the live CaaS OTP, and record exactly one BDT charge. Correlate authoritative carrier settlement with the expected transaction and amount and verify one PDF entitlement. An uncertain result keeps the run open for reconciliation.
- [ ] Restart the app and download the same purchased PDF. Reopen the purchase and verify it does not attempt another charge.
- [ ] Cancel the test subscription and verify cancellation. Record sanitized evidence of consent, settlement, fulfillment, and cleanup. Public release remains a separate decision.
