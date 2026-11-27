# 02: Activate OrderFit Pro from the app

**What to build:** A business owner can review and accept the monthly price, verify a Banglalink billing number, and see the confirmed Pro plan on the Plan screen.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

**Type:** task

- [ ] Align the app and API contract. Owners start signup, business members read their own plan, and core order workflows stay available independently of Pro. Real signup fails closed if the exact price or provider configuration is missing. Local tests use synthetic prices.
- [ ] Capture versioned consent before requesting OTP. Enforce one subscription per business and one business per billing number using durable reservations. Test concurrent claims, including different accepted formats of the same number, and preserve an opaque carrier subscriber identifier.
- [ ] Enforce OTP expiry, attempt caps, throttling, cooldown, and idempotent replay. Reject cross-business and wrong-role access. A changed price requires fresh disclosure and consent.
- [ ] Recover the existing attempt after restart or a lost response. Show activation pending until subscriber-specific evidence confirms entitlement. Deduplicate and authenticate callbacks, handle delayed evidence, and recover stale state through subscriber-specific reconciliation.
- [ ] Verify the mobile-to-API-to-database flow with the mock and disposable PostgreSQL. Confirm OTPs, credentials, and provider references stay out of responses and logs.
