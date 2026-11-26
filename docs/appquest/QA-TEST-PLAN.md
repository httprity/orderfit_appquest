# OrderFit Mobile — QA Test Plan (AppQuest 2.0)

Mapped to the Banglalink AppQuest 2.0 booklet requirements and team task ownership (`QA-01`).

## 1. Automated Backend & Engine Checks

| Requirement | Test Suite / Command | Evidence & Expected Outcome |
|---|---|---|
| Deterministic integer financial math | `cd backend && pytest -q tests/engine/test_money.py` | Integer minor units (`poisha`), half-up bps rounding; zero floats. |
| Reference golden parity (22 cases) | `python docs/architecture/orderfit/fixtures/reference_engine.py --check` | Exact match against all 22 golden fixture diagnostics. |
| Cheque dishonour stress (`EN-07`) | `cd backend && pytest -q tests/engine/test_dishonour.py` | 42/42 cases pass including validation blocks and recoveries. |
| Engine/AI safety & Applink isolation | `cd backend && pytest -q tests/engine/test_engine_boundaries.py` | Engine never imports AI, DB, network, or Applink SDKs. |
| Health, Neon TLS, CORS & Render hardening | `cd backend && pytest -q tests/test_health.py` | `/health` 200, `/ready` 503 without mobile DB, Neon requires `sslmode=verify-full`, `/docs` hidden when `RENDER=true`. |
| Applink client vs official mock server | `cd backend && pytest -q tests/test_applink.py` | Zero `BAD` payloads on `mock-applink.mjs`; handles `/fail/`, `/fail-E1850/`, `/variant/`, `/timeout/`, password redaction, and RBAC. |
| PostgreSQL RLS, auth, orders & execution | `cd backend && ORDERFIT_MOBILE_TEST_DOCKER=1 pytest -q tests/test_mobile_postgres.py` | Tenant isolation enforced for `mobile_runtime`, step-up approval, idempotency conflicts. |

## 2. Automated Mobile Checks

| Requirement | Command | Expected Outcome |
|---|---|---|
| Code style & React rules | `cd mobile && npm run lint` | 0 ESLint errors. |
| TypeScript static safety | `cd mobile && npm run typecheck` | 0 `tsc --noEmit` errors. |
| Policy-aware counter-terms | `cd mobile && node --experimental-strip-types scripts/check-order-fitting.mjs` | Feasibility & reserve preservation checks pass. |
| Contrast & prototype integrity | `cd mobile && node --experimental-strip-types scripts/check-prototype.mjs` | 44 WCAG contrast pairs & chart verdicts pass. |
| Feature gating & sandbox execution | `cd mobile && node --experimental-strip-types scripts/check-availability.mjs && node --experimental-strip-types scripts/check-sandbox-execution.mjs` | Unconfirmed prices block subscription/CaaS initiation; sandbox flags isolated. |

## 3. Manual & Device Acceptance Checklist (`QA-03` / `QA-04`)

- [ ] **Android Device / Emulator:** Cold start, sign-in (`BE-01`), create customer & order, view cash breach chart, toggle English/Bengali, submit counter-proposal, password step-up approval.
- [ ] **iOS Simulator / Device:** Repeat core navigation, scroll charts without overflow, verify safe-area headers & keyboard avoidance.
- [ ] **Limited Production Applink (`QA-04`):**
  - Run `ApplinkClient.base_size()` with `APP_019222` credentials -> confirm `S1000`.
  - Link whitelisted Banglalink MSISDN -> receive OTP -> verify -> mirror transitions to `REGISTERED`.
  - Send reserve-breach SMS alert -> verify receipt on whitelisted handset.
  - Text `STOP` to `21213` with keyword `orderfit` -> verify `/applink/callbacks/sms/mo` unsubscribes and updates mirror to `UNREGISTERED`.
  - **USSD Exception:** Documented as blocked on Banglalink NOC shortcode `213` subcode allocation; verified against mock server until subcode is assigned.
