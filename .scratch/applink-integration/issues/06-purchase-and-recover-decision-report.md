# 06: Purchase and recover a decision report PDF

**What to build:** A business owner with an active Pro plan can mock-purchase one PDF of a saved evaluation revision and recover the same purchase after an interruption.

**Blocked by:** 02, 03.

**Status:** ready-for-agent

**Type:** task

- [ ] Disclose a server-resolved one-off BDT price and bind consent to the business, saved evaluation revision, purpose and verified billing number. Real purchase remains gated by price and CaaS provisioning.
- [ ] Persist the carrier transaction identity before step one. Reopening, double submission, and timeouts recover the same attempt. OTP sent and OTP submitted remain distinct from `PAID`. An unresolved outcome stays `UNKNOWN` until authoritative evidence resolves it.
- [ ] Accept settlement only for the matching transaction and amount. Prove duplicate, delayed, and mismatched callbacks do not create an extra charge or PDF entitlement.
- [ ] Generate the PDF from the purchased revision. Retry fulfillment after generation failure under the existing paid purchase. Verify authorized repeat downloads after plan lapse, blocked cross-business downloads, and a separate purchase for another revision.
- [ ] Verify the full purchase and download through the app, mock, and disposable PostgreSQL, including lost responses and restarting the app.
