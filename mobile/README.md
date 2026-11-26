# OrderFit Mobile

React Native (Expo SDK 58, Expo Router, TypeScript) client for OrderFit, for iOS and Android.
Part of AppQuest 2.0: see [docs/appquest](../docs/appquest/README.md) for roles, Applink
integration and system design.

## Requirements

- **Node.js 22.13 or newer.** Expo SDK 58 does not support Node 20.
- Expo Go on a phone, or an Android emulator / iOS simulator. Native modules added later may
  need a development build (`npx expo run:android`, or `npx eas-cli@latest build --profile development`).

## Run

Docker Compose starts Expo, the API, and PostgreSQL together. See the
[mobile stack commands](../backend/README.md#start-and-stop-the-mobile-stack).
For host Expo with hot reload, start only the Compose `api` service and run:

```bash
npm ci
cp .env.example .env.local    # if you do not already have it
npm start
```

- `EXPO_PUBLIC_DATA_MODE=mock` uses synthetic data in `src/lib/mock/`. Use a throwaway password.
  The `@rahmantraders.example` accounts use `rafiq` for owner, `risk` for risk officer,
  `sales` for commercial lead, `audit` for auditor, and `nasrin` for viewer.
- `EXPO_PUBLIC_DATA_MODE=live` calls `EXPO_PUBLIC_API_URL`. Use `http://127.0.0.1:8001`
  for host browser development. For an Android Studio emulator, use
  `http://10.0.2.2:8001` and launch Metro on the host.
- For Expo Go on a phone, connect both devices to the same trusted network. In
  `backend/.env`, set `ORDERFIT_MOBILE_BIND_ADDRESS` and `ORDERFIT_MOBILE_CLIENT_HOST`
  to the computer's LAN IPv4 address. In `.env.local`, set the API URL to
  `http://<computer-LAN-IP>:8001`, matching the configured API port. Run Compose
  `up` again to apply the changes, then open `exp://<computer-LAN-IP>:8081`
  in Expo Go. Allow inbound TCP 8081 and the API port on the private network
  if Windows Firewall blocks access. For Expo Web over LAN, also add its exact
  origin to `ORDERFIT_MOBILE_CORS_ORIGINS`.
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

`src/lib/api/generated-api.d.ts` currently comes from the legacy web API. Its exporter
runs in `backend_legacy/`. BE-11 will regenerate the types from the mobile API contract.
