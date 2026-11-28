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

## Timed mock demo (target ≤ 2 minutes of talking)

| # | Step | Expected | Android | iOS | Web |
|---|---|---|---|---|---|
| 1 | Cold start; land on Home / overview | Mock KPIs or seeded home content; Bengali default copy is fine | | | |
| 2 | Sign in with a known demo account (password ignored in mock) | Session opens; business context available | | | |
| 3 | Open Orders; select seeded deal (e.g. A104) | Order detail shows mock verdict / risk without calling a carrier | | | |
| 4 | Show evaluation / counter-terms on that order | Deposit ladder or accept/decline language; do **not** claim a live loan offer | | | |
| 5 | Open Cash (chart if present) | Mock cash story; no claim of Neon-backed ledger | | | |
| 6 | Toggle English ↔ Bengali on one screen | Strings switch; persistence is optional | | | |
| 7 | Open Plan / link-number screen if present | Amount may show `TBD`; say price is unset (`SD-01`) and live plan is gated off | | | |
| 8 | Close with limits | State aloud: no live SMS, OTP, subscription, CaaS, or USSD; USSD shortcode blocked (`BE-08`) | | | |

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
