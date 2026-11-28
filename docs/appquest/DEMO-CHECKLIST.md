# OrderFit mock-safe demo checklist (`QA-03`)

Repeatable script for mentors and judges when **carrier SMS, OTP, subscription, CaaS, and USSD are not live**. This checklist does **not** claim a device acceptance run was performed.

Use mock mode unless a separately verified live API is ready (`GET /ready` → `{"status":"ready"}`). Default Expo config is mock (`EXPO_PUBLIC_DATA_MODE` unset).

## Before you start

| Check | How | Pass criteria |
|---|---|---|
| Mobile static checks | `cd mobile && npm run lint && npm run typecheck` | Both exit 0 |
| Prototype scripts (optional) | `cd mobile && node --experimental-strip-types scripts/check-*.mjs` | All exit 0 |
| Backend Applink mock (optional) | `cd backend && uv run --locked pytest -q tests/test_applink.py` | Suite green; mock script is repo-local under `.agents/skills/applink/scripts/` |
| Data mode | App env / Metro banner | `mock` for this script |
| Spoken disclaimer | Opening sentence of the demo | “Numbers are fixtures; Applink is integrated in code and not live on Banglalink today.” |

Record platform (Android / iOS / Expo Web), OS version, app commit SHA, and date. Mark each step **pass**, **fail**, or **blocked** with a one-line note. Do not paste passwords, tokens, or real MSISDNs.

## Timed mock demo (talking time about 2 minutes)

No step places a carrier request or a charge. If a screen is missing, say “unavailable in this build” and continue. Record pass / fail / blocked per platform. This table has **not** been executed on a device.

| Time | Step | Expected | Android | iOS | Web |
|---|---|---|---|---|---|
| 0:00–0:10 | Cold start in mock mode | Home shows fixture KPIs. Bengali default is fine | Keyboard and safe area not relevant yet | Same | A production web build reloads the hosted session for this tab |
| 0:10–0:25 | Sign in with a known demo account | Session opens. Mock ignores the password | SecureStore can keep the session | Same | Web keeps the token in sessionStorage until the tab closes |
| 0:25–0:45 | Open Customers, create one synthetic customer, then Orders, save one draft | The new customer and draft appear in the list. No network call to Applink | Watch the software keyboard covering the amount field | Same, plus home-indicator inset | Form submit must not navigate to a blank tab |
| 0:45–1:10 | Open that order, run or show evaluation | A verdict, risk, and as-of figures appear from fixtures or the local mock engine | Scroll the result; no clipped poisha figures | Same | Same figures as the phone, not a second calculator |
| 1:10–1:25 | Show counter-terms | Deposit ladder or accept/decline copy only. Do not call it a loan | | | |
| 1:25–1:40 | Open Plan if it exists | Amount may show `TBD`. Say the price is unset (`SD-01`) | | | Live plan stays unavailable |
| 1:40–2:00 | Spoken close | “SMS, OTP, subscription, CaaS, and USSD are not live. No charge was sent.” | | | |

### Platform notes

- **Android:** emulator reaches the computer at `10.0.2.2`, not `127.0.0.1`. This mock script does not need that.
- **iOS:** simulator uses `127.0.0.1`. Check the home indicator does not cover the primary button.
- **Web:** no SecureStore. A reload keeps the session for that tab via sessionStorage. CORS does not apply in mock mode.

### If something is unavailable

- Live API `/ready` is not 200: stay in mock. Do not switch `EXPO_PUBLIC_DATA_MODE` to `live`.
- Plan, messages, or cash chart missing: say the live gate is off and show the order verdict instead.
- Carrier buttons: do not tap through to a real MSISDN. Stop and repeat the spoken limit.

### Cleanup

1. Sign out.
2. Leave `EXPO_PUBLIC_DATA_MODE` unset or `mock`.
3. Do not keep a live bearer token in a shared browser profile.
4. Delete any scratch notes that contain a password, token, or real phone number.
5. Mock data is in memory; restarting Metro clears it. There is no production row to delete.

## Explicitly out of scope for this checklist

- Hosted `https://orderfit-api.onrender.com` signup, writes, or `/ready` green
- Whitelisted handset OTP, SMS MO/MT, STOP/STATUS on the carrier, or CaaS charge
- `base_size()` / E1303 / static egress allow-list (`OPS-01`, `SD-04`)
- Installed EAS release acceptance on physical devices (still open; see engineering ticket 17)
- Demo video recording (`QA-06`) and proposal PDF (`SD-06`)

## Live-order path (only after hosted readiness)

Do **not** tick these during a mock demo. When `/ready` is verified separately and `EXPO_PUBLIC_DATA_MODE=live` points at that API:

1. Sign up / sign in against the hosted API.
2. Create customer → order → confirm → evaluate → show verdict.
3. Keep Home / cash chart / messages / Applink plan unavailable if `availability.ts` still gates them.
4. Still do **not** initiate carrier OTP or charges until `SD-01` price and allow-listed egress exist.

## Related docs

- Automated plan: [QA-TEST-PLAN.md](QA-TEST-PLAN.md)
- Standalone device release ticket: [`.scratch/orderfit-mobile-backend/issues/17-verify-standalone-release-on-android-and-ios.md`](../../.scratch/orderfit-mobile-backend/issues/17-verify-standalone-release-on-android-and-ios.md)
- Applink contract: [APPLINK-INTEGRATION.md](APPLINK-INTEGRATION.md)
- Deployment runbook: [DEPLOYMENT-RUNBOOK.md](DEPLOYMENT-RUNBOOK.md)
