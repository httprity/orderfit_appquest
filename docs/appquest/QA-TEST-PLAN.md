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

### Mock-safe mentor/judge demo (`QA-03`)

Use the repeatable script in [DEMO-CHECKLIST.md](DEMO-CHECKLIST.md). It covers cold start, mock sign-in, seeded order verdict, language toggle, and the spoken Applink-not-live disclaimer. It does **not** claim an installed-device acceptance run.

- [ ] **Android (emulator or device):** Complete DEMO-CHECKLIST.md steps 1–8 in mock mode; record pass/fail/blocked.
- [ ] **iOS (simulator or device):** Same steps; note safe-area / keyboard issues if any.
- [ ] **Expo Web (optional):** Same mock path. A reload keeps the tab session; closing the tab signs out.

### Installed release acceptance (still open)

Physical/EAS release runs remain deferred. See [engineering ticket 17](../../.scratch/orderfit-mobile-backend/issues/17-verify-standalone-release-on-android-and-ios.md).

### Limited Production Applink (`QA-04`) — not started

Do not run this until `/ready` is 200, the deployed SHA and migration head are recorded, the callback allow-list is non-empty in production, a real BDT price exists, static egress is allow-listed, credential rotation is confirmed, and there is a separate written approval. No row below has been executed.

| Case | What | Abort |
|---|---|---|
| One whitelisted test MSISDN | Identity only, no second number | Any non-test number |
| Mock subscription | Local mock only until approval | A live register call |
| Mock OTP | Local mock only | A live OTP send or verify |
| SMS receive/send | Mock, then one approved handset check | A broadcast or a retry loop |
| CaaS pending OTP | Mock shows pending, not paid | Any live debit |
| Cleanup | Revoke the test session and note the mock or carrier ids used | Leaving a pending live charge |

### Still unchecked (`QA-04` / `BE-08`)

- [ ] Run `ApplinkClient.base_size()` with `APP_019222` credentials → confirm `S1000` (needs allow-listed static egress; `OPS-01` / `SD-04`).
- [ ] Link whitelisted Banglalink MSISDN → OTP → `REGISTERED` (needs confirmed BDT price; `SD-01`).
- [ ] Send reserve-breach SMS alert → receipt on whitelisted handset.
- [ ] Text `STOP` to the approved shortcode with keyword `orderfit` → MO unsubscribes.
- [ ] **USSD:** Blocked on Banglalink shortcode `213` until a subcode is assigned (`BE-08`).
