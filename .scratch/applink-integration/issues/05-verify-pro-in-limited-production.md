# 05: Verify Pro in Limited Production

**What to build:** Demonstrate the complete Pro journey on a whitelisted Banglalink handset and record evidence for the AppQuest acceptance gate.

**Blocked by:** 01, 02, 03, 04.

**Status:** ready-for-agent

**Type:** task

- [ ] Before running the paid flow, confirm the monthly price, applicable tax treatment, authorized test operator and handset, and provisioned service configuration. Use a synthetic OrderFit business and disclose the actual recurring amount before consent.
- [ ] Exercise in-app consent, real OTP receipt and verification, carrier-confirmed activation, and a displayed handset alert. Trace a genuine provider callback to its durable receipt and resulting state. Distinguish a delivered SMS, a delivery report, and an API acknowledgment in the evidence.
- [ ] Verify app cancellation and SMS opt-out in separate runs. Show suppression while cancellation is pending and verify carrier-confirmed cancellation. Verify the core OrderFit workflow remains available before and after subscription.
- [ ] Account for every test subscription and verify each is cancelled before closing the run. Record unresolved cleanup as a blocker and preserve sanitized evidence without credentials, raw phone numbers, OTPs, or financial documents.
