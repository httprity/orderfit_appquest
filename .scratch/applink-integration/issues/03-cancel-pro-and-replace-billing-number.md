# 03: Cancel Pro and replace the billing number

**What to build:** An owner can cancel in the app. The subscriber can cancel by texting `STOP` or `UNSUB`. The app shows the outcome and supports switching numbers after confirmed cancellation.

**Blocked by:** 02.

**Status:** resolved

**Type:** task

- [x] App cancellation and a valid opt-out SMS suppress alerts immediately, persist cancellation pending, and request cancellation from the carrier. `STOP` and `UNSUB` resolve only to the linked subscription for that number.
- [x] Confirm cancellation in the app or by text only after subscriber-specific evidence. An ambiguous carrier response stays pending and survives restart. Duplicate commands converge and delayed activation evidence cannot re-enable the old plan.
- [x] Preserve the old number reservation while cancellation is pending. Release it after confirmation and require new consent and OTP to activate a replacement. Restrict in-app cancellation and number change to the business owner.
- [x] Verify app and SMS cancellation, unmatched numbers, duplicate callbacks, ambiguous responses, restart recovery, and replacement with the mock and disposable PostgreSQL.

## Evidence

The restricted-runtime API tests in `backend/tests/test_pro_activation.py` pass against the
validating Applink mock and disposable PostgreSQL for app cancellation, SMS `STOP` and `UNSUB`,
duplicate commands and notifications, ambiguous carrier results, restart recovery, alert
suppression, reservation release, and replacement with fresh consent and OTP. The Expo web smoke
test also exercised cancellation from Plan, sign-in after a pending reload, confirmation, and
replacement through the Plan UI at a 390px viewport. Limited Production
verification remains ticket 05.
