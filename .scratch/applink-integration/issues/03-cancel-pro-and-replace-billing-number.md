# 03: Cancel Pro and replace the billing number

**What to build:** An owner can cancel in the app. The subscriber can cancel by texting `STOP` or `UNSUB`. The app shows the outcome and supports switching numbers after confirmed cancellation.

**Blocked by:** 02.

**Status:** ready-for-agent

**Type:** task

- [ ] App cancellation and a valid opt-out SMS suppress alerts immediately, persist cancellation pending, and request cancellation from the carrier. `STOP` and `UNSUB` resolve only to the linked subscription for that number.
- [ ] Confirm cancellation in the app or by text only after subscriber-specific evidence. An ambiguous carrier response stays pending and survives restart. Duplicate commands converge and delayed activation evidence cannot re-enable the old plan.
- [ ] Preserve the old number reservation while cancellation is pending. Release it after confirmation and require new consent and OTP to activate a replacement. Restrict in-app cancellation and number change to the business owner.
- [ ] Verify app and SMS cancellation, unmatched numbers, duplicate callbacks, ambiguous responses, restart recovery, and replacement with the mock and disposable PostgreSQL.
