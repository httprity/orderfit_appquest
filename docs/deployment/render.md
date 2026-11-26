# Deploying the backend on Render

## Mobile API: hosted smoke test, 26 Nov 2026

Public base: **https://orderfit-api.onrender.com**. The Render dashboard for
`orderfit-api` showed [`9c88139`](https://github.com/md-sazid9089/orderfit_appquest/commit/9c88139c44f5577694c83cc3827311b1866d40d1).
The live OpenAPI title was `OrderFit Mobile API`. This service uses `backend/`,
not the root Blueprint's `backend_legacy/`. Its readiness probe does not require a worker.

**External HTTPS observations, 11:07 UTC**, before the fix below. Times are curl
total wall-clock times from the probe client, not server processing times.

| Request | HTTP/2 | Response excerpt or relevant headers | Total |
|---|---:|---|---:|
| `GET /health` (60 s timeout) | 200 | `application/json`, `{"status":"ok"}` | 0.244 s |
| `GET /ready` (30 s timeout) | 503 | `application/json`, `x-render-origin-server: uvicorn`, `{"status":"unavailable"}` | 0.654 s |
| `GET /docs` | 200 | `text/html`; public, not secured | 0.241 s |
| `GET /openapi.json` | 200 | `application/json`, OpenAPI 3.1.0; public | 0.253 s |
| `OPTIONS /health` (Origin `http://localhost:8081`, requested method `GET`) | 405 | No `Access-Control-Allow-Origin` | 0.232 s |

**Cold start:** after more than 16 minutes without a probe from this client,
`GET /health` started at 11:23:43 UTC and returned HTTP 200 with a response
dated 11:24:07 UTC (**about 24 s**). Render logs confirmed shutdown at 11:22:23
and application startup at 11:24:03. The next warm request returned
`{"status":"ok"}` in **0.244 s**. `/ready` still returned 503 after wake-up.

**Database evidence (read-only).** Render had `DATABASE_URL` but not
`ORDERFIT_MOBILE_DATABASE_URL`. Its pooled URL selects `orderfit_runtime` on
`orderfit` with `sslmode=verify-full`. Neon reported PostgreSQL 17.12 and that
same `current_user`, not the database owner, with no superuser, bypass-RLS,
create-role or create-database privileges. This verifies the configured login,
not a successful connection from the deployed mobile process: the deployed
settings ignore `DATABASE_URL`.

| Migration lineage | Repository head at the tested commit | Hosted evidence |
|---|---|---|
| Legacy web | `0025_admin_read_isolation` | `public.alembic_version` on `orderfit` has this revision |
| Mobile | `0001_mobile_schema` (`cd backend && uv run --frozen alembic heads`) | No `orderfit_mobile` database or `mobile` schema on the inspected target |

**Safe cutover, not yet deployed:**

1. Provision a **separate mobile database** with migration owner `mobile_migrator`
   and restricted login `mobile_runtime` (the role named by the mobile migrations).
   Never run mobile migrations or stamp the
   mobile head on `orderfit`; its Alembic version table belongs to the legacy app.
2. In an operator shell only, set `ORDERFIT_MOBILE_MIGRATION_URL` to the direct
   mobile migrator URL with verified TLS. Confirm the database/role and inspect
   `uv run --frozen alembic current` from `backend/` before upgrading. On the
   verified new target, `uv run --frozen alembic upgrade head`, then confirm
   `current` matches `heads` from the exact release being deployed, not the
   historical head in the table. Do not set the migration URL in the Render runtime.
3. Point `ORDERFIT_MOBILE_DATABASE_URL` (preferred) or `DATABASE_URL` at the
   **mobile** runtime login/database. The expected database name is `orderfit_mobile`;
   set `ORDERFIT_MOBILE_DATABASE_NAME` only if the dedicated target has another
   name. The API ignores non-matching URLs before opening a connection.
   Use `postgresql+psycopg://`, Neon
   `sslmode=verify-full&sslrootcert=system` and `SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt`.
   The Neon pooler rejected `options="-c statement_timeout=2000"` at connect
   time; `SET LOCAL statement_timeout = 2000` succeeded (`SHOW statement_timeout`
   returned `2s`). The updated API sets it per transaction.
4. Deploy the reviewed mobile image from `backend/Dockerfile` with `backend/`
   as the build context. Re-run all five probes above. Expect health/readiness
   200, docs/OpenAPI 404 on Render, and CORS 200 echoing only the allowed
   origin (configure `ALLOWED_ORIGINS` as a JSON list). Local tests against a
   disposable PostgreSQL 17 returned readiness 503 before the migration, 200
   afterward using the runtime login, and 503 with the migration owner.

**OPS-01 remains in progress.** Public liveness alone does not establish mobile
database readiness, migrations, or a static egress IP. Render's Connect panel
listed `74.220.52.0/24` and `74.220.60.0/24` as shared outbound ranges, not a
dedicated IP. No paid resource or production schema change was made for this test.

## Legacy web backend reference

The following sections describe the separate legacy architecture, **not** the
currently deployed mobile service. In the paid configuration, Render runs migrations
before the API starts. Render keeps the migration
secret on the API service so its pre-deploy command can use it; the custom API
command removes it before starting the long-running server process. API and worker
use separate restricted database logins.
Documents use one private external S3-compatible bucket with separate API and worker
credentials. Render disks are not shared between services. The Blueprint does not
provision the bucket or its access policies, and hosted acceptance remains required.

This guide covers the FastAPI API and background worker in `backend_legacy/`.
The frontend runs on Vercel (`web/`), the database on Neon.
See [Vercel deployment](vercel.md) for the frontend side and
[Neon connection review](../evidence/reports/neon_connection_review.md) for database setup.

## 0. Historical legacy deployment (24 Nov 2026; superseded on the public URL)

| Item | Value |
|---|---|
| Public URL | https://orderfit-api.onrender.com |
| Liveness | https://orderfit-api.onrender.com/health (200 `{"status":"ok"}`) |
| Readiness | https://orderfit-api.onrender.com/ready (503 by design: `database`, `schema_current`, `storage` true; `worker` false) |
| API docs | Disabled in production (`/docs`, `/openapi.json` return 404) |
| Render service | `orderfit-api`, Docker, Free plan, Singapore, branch `main`, auto-deploy on commit |
| Build | `./backend_legacy/Dockerfile`, context `./backend_legacy`, image `CMD` (`python -m orderfit.api.serve`, binds `0.0.0.0:$PORT`) |
| Health check | `/health` |
| Database | Neon project `orderfit-appquest` (free, AWS ap-southeast-1, Postgres 17), database `orderfit`, schema `0025_admin_read_isolation` |
| Runtime login | `orderfit_runtime` via the Neon pooler (`NOSUPERUSER NOBYPASSRLS NOCREATEROLE`); `DATABASE_URL_DIRECT` is never set on Render |
| Outbound IPs | Shared Render Singapore ranges `74.220.52.0/24`, `74.220.60.0/24` (not dedicated; a Render Dedicated IP is needed for a unique static IP) |

Environment variables set on the service: `DATABASE_URL`, `SESSION_SECRET`, `ACCOUNT_FINGERPRINT_KEY` (secrets) and the non-secret values in `render.yaml`, including `SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt` (psycopg's bundled libpq otherwise fails `sslrootcert=system` verification) and `ALLOWED_ORIGINS=["http://localhost:8081"]`.

Free-plan limits: the instance sleeps after 15 idle minutes (about 50 s cold start); there is no pre-deploy step and no worker, so background jobs (evaluations, extraction) do not run; `/tmp` document storage is lost on restart.

Schema changes: before deploying a new migration, run from an operator shell with the Neon owner **direct** URL in `DATABASE_URL_DIRECT` (`postgresql+psycopg://...@<endpoint>.c-5.ap-southeast-1.aws.neon.tech/orderfit?sslmode=verify-full&sslrootcert=system`):

```text
cd backend_legacy
uv run --frozen alembic upgrade head
RUNTIME_LOGIN=orderfit_runtime WORKER_LOGIN=orderfit_worker_login uv run --frozen python -m orderfit.store.provision
```

Applink callbacks: the routes in `backend_legacy/orderfit/applink/callbacks.py` are not mounted, so `/applink/callbacks/*` returns 404. They must not be registered with Applink until BE-04 mounts them with verified authentication, persistence and idempotency.

Troubleshooting: `certificate verify failed` → `SSL_CERT_FILE` missing; `Remote database connections require sslmode=verify-full` → fix the URL query; `Migration credentials must not be injected into API` → remove `DATABASE_URL_DIRECT` from the service.

## 1. How requests flow

```
Browser ──https──> https://<app>.vercel.app
                      └─ /api/v1/* ──rewrite──> https://orderfit-api.onrender.com/api/v1/*

Render (API web service)                     Neon (PostgreSQL)
  ├─ API process ──DATABASE_URL────────────> pooled API runtime login
  └─ pre-deploy: alembic ──DATABASE_URL_DIRECT──> direct migrator login

Render (background worker)
  └─ worker process ──DATABASE_URL─────────> pooled worker login

API and worker ──private S3-compatible store──> source document bytes
```

The browser only ever talks to the Vercel origin. Vercel's server-side rewrite
proxies `/api/v1/*` to the Render API, keeping the session cookie first-party.

## 2. Architecture on Render

OrderFit requires **two processes** from a single Docker image:

| Render service type | Process | Database login |
|---|---|---|
| **Web Service** (`orderfit-api`) | `python -m orderfit.api.serve` after removing `DATABASE_URL_DIRECT` | `orderfit_runtime` via `DATABASE_URL` |
| **Background Worker** (`orderfit-worker`) | `python -m orderfit.workflow.worker` | `orderfit_worker_login` via `DATABASE_URL` |

Both share the same `backend_legacy/Dockerfile`. The worker overrides the image's CMD
via `dockerCommand` in `render.yaml`.

### Private document storage

Render disks are private to one service and cannot back this API/worker pair.
The Blueprint therefore selects the backend's existing S3-compatible adapter.
Configure one private bucket and distinct API and worker credentials in Render.
Both processes must access the same generated business/deal/document keys.
Their policies also need the `_orderfit/readiness/*` canary path for storage
readiness checks. Grant `PutObject`, `GetObject`, and `DeleteObject` only for
`_orderfit/readiness/*` and the three-UUID-deep document keys. Bucket listing,
public ACLs and public access are unnecessary. Block public access and require
TLS; do not put document bytes in PostgreSQL.

For a provider other than AWS, set the same HTTPS `DOCUMENT_S3_ENDPOINT_URL`
on both services. The endpoint path, query and embedded credentials are rejected
by runtime validation. The repository's adapter tests verify request behavior;
they do not verify a provider's bucket policy or restore procedure.

## 3. Prerequisites

Before deploying to Render, ensure:

1. **Neon database and logins are prepared.** The current source schema head is
   `0023_account_access`; the pre-deploy migration advances the selected database.
   Use separate non-owner API/worker logins and a migration-only direct login.
   (see [Neon connection review](../evidence/reports/neon_connection_review.md)).
2. **Neon owner password is rotated** if previously committed to Git
   (commit `eb5758b`).
3. **Vercel frontend is deployed** with `API_INTERNAL_URL` ready to point at
   the Render API URL.
4. **Private object storage is ready.** Create the bucket outside this Blueprint,
   block public access, enable encryption, and issue separate API/worker keys with
   the required restricted object permissions. Verify a synthetic cross-service
   write/read/delete and the configured retention/backup plan before production.

## 4. Deploy with the Render Blueprint

The repository includes [`render.yaml`](../../render.yaml), a
[Render Blueprint](https://docs.render.com/blueprint-spec) that declares both
services, their environment variables, disks and the pre-deploy migration command.

### Step 1: Create the Blueprint Instance

1. Go to the [Render Dashboard](https://dashboard.render.com/).
2. Click **New** → **Blueprint Instance**.
3. Connect the `md-sazid9089/Order_Fit` repository, branch `deployment`.
4. Render detects `render.yaml` and shows the two services.

### Step 2: Set secret environment variables

Variables marked `sync: false` in `render.yaml` must be set manually in the
Render dashboard for each service. **Never commit these values.**

#### API service (`orderfit-api`)

| Variable | Value | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://<runtime_user>:<password>@<neon-pooler-host>/<db>?sslmode=verify-full&sslrootcert=system` | Restricted runtime login |
| `DATABASE_URL_DIRECT` | `postgresql+psycopg://<migrator>:<password>@<neon-direct-host>/<db>?sslmode=verify-full&sslrootcert=system` | Migration-only login; configured on API service for pre-deploy, removed before Uvicorn starts |
| `SESSION_SECRET` | ≥ 32 random chars | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `ACCOUNT_FINGERPRINT_KEY` | ≥ 32 random chars, different from SESSION_SECRET | Same generation command |
| `ALLOWED_ORIGINS` | `["https://orderfit.vercel.app"]` | Exact Vercel production origin |
| `OPENAI_API_KEY` | (empty or your key) | Only needed when `LLM_MODE=live` |
| `DOCUMENT_S3_BUCKET`, `DOCUMENT_S3_REGION` | Same private bucket and region used by worker | Required for S3 storage |
| `DOCUMENT_S3_ENDPOINT_URL` | Empty for AWS; otherwise the provider's HTTPS endpoint | Same value on API and worker |
| `DOCUMENT_S3_ACCESS_KEY_ID`, `DOCUMENT_S3_SECRET_ACCESS_KEY` | API-specific credentials | Keep private; grant only required object actions and key paths |

#### Worker service (`orderfit-worker`)

| Variable | Value | Notes |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://<worker_user>:<password>@<neon-pooler-host>/<db>?sslmode=verify-full&sslrootcert=system` | Worker login (not the API runtime login) |
| `SESSION_SECRET` | Same value as API | Shared for token validation |
| `ACCOUNT_FINGERPRINT_KEY` | Same value as API | Shared for fingerprint checks |
| `ALLOWED_ORIGINS` | Same value as API | Worker validates configuration at startup |
| `OPENAI_API_KEY` | (empty or your key) | Only when `LLM_MODE=live` |
| `DOCUMENT_S3_BUCKET`, `DOCUMENT_S3_REGION` | Same private bucket and region used by API | Required for S3 storage |
| `DOCUMENT_S3_ENDPOINT_URL` | Empty for AWS; otherwise the provider's HTTPS endpoint | Same value on API and worker |
| `DOCUMENT_S3_ACCESS_KEY_ID`, `DOCUMENT_S3_SECRET_ACCESS_KEY` | Worker-specific credentials | Keep separate from API credentials; grant only required object actions and key paths |

### Step 3: Deploy

Click **Apply** in the Blueprint Instance. Render will:

1. Build the Docker image from `backend_legacy/Dockerfile`.
2. Run `alembic upgrade head` (pre-deploy command) with `DATABASE_URL_DIRECT`.
3. Start the API web service on Render's `PORT`; the health check uses `/health`.
4. Build and start the worker service.

### Step 4: Update Vercel

In the Vercel project settings, set:

```
API_INTERNAL_URL = https://orderfit-api.onrender.com
```

(Use the actual URL shown in the Render dashboard for the `orderfit-api` service.)

### Step 5: Smoke test

- [ ] `https://orderfit-api.onrender.com/health` returns `{"status": "ok"}`.
- [ ] Vercel app at `https://<app>.vercel.app` shows the connection indicator as connected.
- [ ] Sign up and sign in work; the session cookie survives a page reload.
- [ ] Creating an order and running an evaluation completes (worker processes the job).
- [ ] A direct cross-origin `POST` to the Render URL is rejected (`403 CSRF_REJECTED`).

## 5. Manual deploy (without Blueprint)

If you prefer to create services manually instead of using the Blueprint:

### API Web Service

| Setting | Value |
|---|---|
| Name | `orderfit-api` |
| Environment | Docker |
| Repo | `md-sazid9089/Order_Fit` |
| Branch | `deployment` |
| Dockerfile Path | `./backend_legacy/Dockerfile` |
| Docker Context | `./backend_legacy` |
| Pre-Deploy Command | `alembic upgrade head` |
| Docker Command | `/bin/sh -ec 'unset DATABASE_URL_DIRECT; exec python -m orderfit.api.serve'` |
| Health Check Path | `/health` (liveness; use `/ready` for acceptance checks) |
| Plan | Starter ($7/mo) or higher |
| Document storage | Private external S3-compatible bucket; no Render disk |

Set environment variables as listed in Step 2 above.

### Background Worker

| Setting | Value |
|---|---|
| Name | `orderfit-worker` |
| Environment | Docker |
| Repo | `md-sazid9089/Order_Fit` |
| Branch | `deployment` |
| Dockerfile Path | `./backend_legacy/Dockerfile` |
| Docker Context | `./backend_legacy` |
| Docker Command | `python -m orderfit.workflow.worker` |
| Plan | Starter ($7/mo) or higher |
| Document storage | Same private external bucket, with separate worker credentials; no Render disk |

Set environment variables as listed in Step 2 above.

## 6. Known limits and operational notes

- **Proxy trust requires the actual network path.** The API honors forwarded
  addresses only from entries in `TRUSTED_PROXY_IPS`; it never trusts all peers.
  Verify the real proxy addresses on the selected Render/Vercel route before
  configuring this setting. Without verified proxy ranges, source-based throttling
  sees the direct peer and hosted rate-limit acceptance remains open.
- **Render free tier is unsuitable.** Free web services spin down after 15
  minutes, causing 50+ second cold starts that will time out Vercel's proxy
  rewrite. The worker also needs to run continuously. Use at least the Starter
  plan.
- **Object storage is external.** Render disks are per-service. The S3 adapter
  uses separate process credentials, but this manifest cannot establish the
  provider's private bucket policy, versioning, backup retention, or restore.
- **Preview environments.** Render Blueprint supports
  [preview environments](https://docs.render.com/preview-environments) for pull
  requests. Each preview gets its own URL. Add preview API URLs to Vercel
  preview deployments' `API_INTERNAL_URL` and to the API's `ALLOWED_ORIGINS`.
- **Log drain.** Render supports log drains to external services. Enable this
  for production monitoring. Never log credentials, session tokens or financial
  payloads.
- **Credential rotation.** Rotate `SESSION_SECRET` and
  `ACCOUNT_FINGERPRINT_KEY` by setting new values in the Render dashboard and
  redeploying. Existing sessions will be invalidated. Rotate Neon passwords
  through Neon's console and update the Render environment variables.
- **Demo views.** The landing-page simulator is illustrative; use saved orders for
  persisted evaluation and sandbox workflows.


## Stress remediation reconciliation — 16 October 2026

Current required sole revision is `0019_merge_passkey_roles`, which joins
`0018_passkey_mfa` and `0017_merge_heads` (the Neon role branch). `/ready` requires an
unexpired global worker heartbeat as well as restricted DB/schema/storage checks;
`backlog_seconds` is separate. Keep process liveness `/health` for service restart
monitoring so a worker outage does not restart a healthy API. Reserve one extra
restricted DB connection per worker for liveness; do not inject migration access.
See the [integration contract](../contracts/stress-remediation.md),
[current evidence](../evidence/reports/backend_stress_remediation_2026-10-16.md) and
[executable external acceptance procedures](external-acceptance.md).
Hosted acceptance and historical credential rotation remain unverified.
