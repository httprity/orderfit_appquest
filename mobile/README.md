# OrderFit Mobile

React Native (Expo SDK 58, Expo Router, TypeScript) client for OrderFit, for iOS and Android.
Part of AppQuest 2.0: see [docs/appquest](../docs/appquest/README.md) for roles, Applink
integration and system design.

## Requirements

- **Node.js 22.13 or newer.** Expo SDK 58 does not support Node 20.
- Expo Go on a phone, or an Android emulator / iOS simulator. Native modules added later may
  need a development build (`npx expo run:android`, or `npx eas-cli@latest build --profile development`).

## Run

```bash
npm install
cp .env.example .env.local    # mock mode by default: no backend needed
npm start                     # scan the QR code with Expo Go
```

- `EXPO_PUBLIC_DATA_MODE=mock` uses synthetic data in `src/lib/mock/`. Use a throwaway password.
  The `@rahmantraders.example` accounts use `rafiq` for owner, `risk` for risk officer,
  `sales` for commercial lead, `audit` for auditor, and `nasrin` for viewer.
- `EXPO_PUBLIC_DATA_MODE=live` calls `EXPO_PUBLIC_API_URL`. A phone cannot reach your laptop's
  `localhost`: use the laptop's LAN IP or the deployed HTTPS backend. Live writes need task BE-01.
- Never put secrets in `EXPO_PUBLIC_*`: they are bundled into the app. Applink credentials live
  only on the backend. See the [prototype review](../docs/appquest/MOBILE-DESIGN-REVIEW.md)
  for verified behavior and live acceptance gaps.

If the system drive is full, Metro fails with `ENOSPC`. Point its temp folder elsewhere, for
example `set TMP=E:\banglalink\mobile\.tmp` (Windows) before `npm start`.

## Checks

```bash
npm run lint
npm run typecheck
npx expo-doctor
node --experimental-strip-types scripts/check-prototype.mjs
node --experimental-strip-types scripts/check-order-fitting.mjs
```

## Layout

| Path | What |
|---|---|
| `src/app/` | Routes only (Expo Router). Authenticated tabs, order workflow, records, and Plan |
| `src/components/` | Shared UI |
| `src/lib/api/` | API client (Bearer + Idempotency-Key), generated types, OrderFit and Applink endpoints |
| `src/lib/auth/` | SecureStore token and session provider |
| `src/lib/mock/` | Synthetic demo data |

`src/lib/api/generated-api.d.ts` is copied from `web/lib/generated-api.d.ts`. Regenerate with
`python -m orderfit.contracts.export` in `backend/`, then copy. Do not edit by hand.
