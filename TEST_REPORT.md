# Test report

Verification used Node 24.11.1, npm 11.6.2, Python 3.12.9 and native PostgreSQL
16 on Windows. Browser tests use a production Expo export, a same-origin
loopback `/api` proxy, restricted runtime login and an in-memory account mailbox.
The carrier tests use the repository mock server.
[Reproduction commands](docs/development.md#verification)

| Check | Evidence |
|---|---|
| Financial reference | All 22 reference cases matched. The independent reference self-test returned zero failures. |
| Configuration | actionlint, tracked YAML duplicate-key and syntax checks, and Docker Compose config validation passed. The Docker daemon was unavailable on this host. |
| Backend full suite | 959 passed, 0 failed, 0 skipped using disposable PostgreSQL. This rerun followed fixes for eight failures in the first full run. One Starlette TestClient deprecation warning remains. |
| Final provider regression | 45 passed, 0 failed after the redirect-refusal change, including mock carrier, AI adapter and account recovery tests. |
| Backend source and dependencies | Ruff passed, Alembic has one head, and pip-audit reported no known production dependency vulnerabilities. The suite emitted one Starlette TestClient deprecation warning. |
| Migration recovery and API declarations | On disposable PostgreSQL, downgraded 0044 to 0042 and returned to 0044, preserving 36,000 orders and 4,000 postings. Regenerated OpenAPI TypeScript declarations matched byte for byte. |
| Client scripts | All 12 `mobile/scripts/check-*.mjs` scripts passed, including deadline/cancellation, session lifecycle and finance checks. |
| Production exports | Local Expo web, iOS, and Android exports completed. `npm ci`, lint, type checking, SDK compatibility, and all 20 Expo Doctor checks passed. npm audit reported zero vulnerabilities. |
| Final browser suite | 5 passed, 0 failed, 4 intentional project skips on the same-origin `/api` proxy. |
| Browser session security | Chromium verified the `HttpOnly` cookie, absence of the legacy browser bearer key, reload restoration, origin rejection, CSRF-protected writes, password reset revocation and server logout. A final PostgreSQL session test also rejects untrusted origins and missing/invalid CSRF tokens. |
| Browser register coverage | Chromium, Firefox and WebKit passed Bangla order and cash posting searches, English buyer search, customer creation, second-page cursor propagation, stale-response protection and network retry. Each checked Orders for horizontal overflow at 360×800, 390×844, 768×1024, 1366×768, 1440×900 and 1920×1080. |
| Browser cash history coverage | Chromium, Firefox and WebKit loaded the next page of cash obligations and history through the same-origin proxy. |
| Browser financial coverage | Chromium saved cash settings, created a buyer and order, edited it, confirmed inputs, reloaded the same evaluation, previewed a what-if, accepted the original terms and recorded a cancellation. |
| Browser account recovery | Chromium covered signup, invalid credentials, refresh, logout, email verification via synthetic mailbox, password reset confirmation, revocation of a pre-existing session, sign-in with the new password and an unauthenticated route guard. |
| Tracker | `python scripts/tasks.py check` passed. |

The Playwright financial and recovery write journeys run once on Chromium.
The register journey runs on all three browser engines. The four project skips
are intentional repetitions of the two Chromium-only journeys. Browser coverage
still lacks a real membership-switch journey, idle-expiration simulation and
the mock Applink lifecycle. Backend and client script coverage exercise those
capabilities separately.

Hosted CI, provider credentials and delivery, native device runtime, full
deployed Vercel rewrite and CSP behavior, EC2 and Neon coordination, and hosted
database restore were not covered by the local test run.

Live-host spot check on 2026-12-17: the configured EC2 API returned HTTP 200
from `/health` and `/ready` (`server: uvicorn`, `via: 1.1 Caddy`). Its
`/openapi.json` lists HTTP Bearer auth and omits the candidate web-session
routes. An untrusted-origin preflight was rejected with HTTP 400. The known
GitHub Pages site returned HTTP 404; no Vercel deployment URL was available in
the checkout to verify its rewrite, cookie forwarding, or CSP headers. These
observations confirm the candidate security fix has not reached the live API.
The deployment authorization was subsequently granted, but this workspace has
no authenticated Vercel CLI session, deployment project/URL, AWS deployment
credentials, or Neon connection configured. No hosted release or migration
was run; production acceptance remains blocked on access to those targets.
