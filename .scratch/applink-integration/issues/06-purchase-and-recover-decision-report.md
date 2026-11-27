# 06: Purchase and recover a decision report PDF

**What to build:** A business owner with an active Pro plan can mock-purchase one PDF of a saved evaluation revision and recover the same purchase after an interruption.

**Blocked by:** 02, 03.

**Status:** resolved

**Type:** task

- [x] Disclose a server-resolved one-off BDT price and bind consent to the business, saved evaluation revision, purpose and verified billing number. Real purchase remains gated by price and CaaS provisioning.
- [x] Persist the carrier transaction identity before step one. Reopening, double submission, and timeouts recover the same attempt. OTP sent and OTP submitted remain distinct from `PAID`. An unresolved outcome stays `UNKNOWN` until authoritative evidence resolves it.
- [x] Accept settlement only for the matching transaction and amount. Prove duplicate, delayed, and mismatched callbacks do not create an extra charge or PDF entitlement.
- [x] Generate the PDF from the purchased revision. Retry fulfillment after generation failure under the existing paid purchase. Verify authorized repeat downloads after plan lapse, blocked cross-business downloads, and a separate purchase for another revision.
- [x] Verify the full purchase and download through the app, mock, and disposable PostgreSQL, including lost responses and restarting the app.

## Evidence

The report purchase API was exercised against disposable PostgreSQL with the restricted
runtime login and the validating Applink mock. Tests cover owner-only consent, billing
freshness, changing inputs under a replay key, duplicate and mismatched settlement,
an unresolved debit timeout, renderer failure and retry, repeat member downloads after
Pro lapse, and cross-business download rejection.

Expo web at 390px dropped both purchase and OTP responses after server processing,
reloaded and reopened the purchase from Plan, and downloaded identical PDFs twice
after a matching mock notification. Native sharing is pending device verification,
and ticket 07 owns real-price, provisioning, and Limited Production validation.
