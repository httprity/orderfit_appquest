# Standalone Mobile Backend Deployment Runbook

This runbook covers preparing, validating, operating, and recovering the standalone OrderFit mobile API (`backend/`) and its dedicated PostgreSQL database (`orderfit_mobile`).

> **Scope boundary:** The legacy web backend (`backend_legacy/`) and its deployment guides (`docs/deployment/`) are separate. Do not share databases, migration URLs, or environment variables between `backend_legacy/` and `backend/`. This runbook records local disposable validation only and does not deploy to a hosted environment.

---

## 1. Configuration Names

### Backend API & Migration Environment (`backend/`)

Defined in [`backend/orderfit_mobile/config.py`](../../backend/orderfit_mobile/config.py), [`backend/migrations/env.py`](../../backend/migrations/env.py), [`backend/compose.yaml`](../../backend/compose.yaml), and [`backend/.env.example`](../../backend/.env.example):

| Variable | Used By | Purpose |
|---|---|---|
| `ORDERFIT_MOBILE_DATABASE_URL` | API process (`orderfit_mobile.api.main:app`) | `postgresql+psycopg://` connection string for the restricted `mobile_runtime` role. Remote databases must use verified TLS (e.g., `?sslmode=verify-full`). |
| `ORDERFIT_MOBILE_MIGRATION_URL` | Alembic (`alembic upgrade head`) & CLI (`provision_demo`) | `postgresql+psycopg://` connection string for the non-superuser `mobile_migrator` role. **Never** pass this variable to the long-running API process. |
| `ORDERFIT_MOBILE_CORS_ORIGINS` | API process | JSON array of exact Expo Web origins (e.g., `'["http://127.0.0.1:8081","http://localhost:8081"]'`). Native iOS/Android clients do not use CORS. |
| `ORDERFIT_MOBILE_BOOTSTRAP_PASSWORD` | Local Compose `db` init only | Password for `mobile_bootstrap` when initializing a fresh `postgres:17-alpine` volume. |
| `ORDERFIT_MOBILE_MIGRATOR_PASSWORD` | Local Compose `db` init & `migrate` | Password for `mobile_migrator`. |
| `ORDERFIT_MOBILE_RUNTIME_PASSWORD` | Local Compose `db` init & `api` | Password for `mobile_runtime`. |
| `ORDERFIT_MOBILE_API_PORT` | Local Compose `api` | Host port mapped to container port `8000` (default `8001`). |
| `ORDERFIT_MOBILE_BIND_ADDRESS` | Local Compose `api` & `expo` | Host bind IP (default `127.0.0.1`; set to LAN IPv4 for physical devices on a trusted network). |
| `ORDERFIT_MOBILE_CLIENT_HOST` | Local Compose `expo` | `REACT_NATIVE_PACKAGER_HOSTNAME` for Expo Metro (default `127.0.0.1`). |

### Mobile Client Environment (`mobile/`)

Defined in [`mobile/src/lib/config.ts`](../../mobile/src/lib/config.ts) and [`mobile/.env.example`](../../mobile/.env.example):

| Variable | Purpose |
|---|---|
| `EXPO_PUBLIC_DATA_MODE` | `mock` (synthetic data, default in `config.ts`) or `live` (calls `EXPO_PUBLIC_API_URL`). |
| `EXPO_PUBLIC_API_URL` | Base URL of the standalone mobile API as reachable from the client device (default `http://127.0.0.1:8001`). |

---

## 2. Database Roles & Least-Privilege Separation

Initialized by [`backend/db/init.sql`](../../backend/db/init.sql) and governed by [`backend/migrations/versions/`](../../backend/migrations/versions/):

| Role | Privileges | Usage |
|---|---|---|
| `mobile_bootstrap` | Local Compose superuser (`POSTGRES_USER`) | Runs `01-mobile-roles.sql` on first database volume creation only. Not used by migrations or the API. |
| `mobile_migrator` | Non-superuser owner of `orderfit_mobile` (`ALTER DATABASE orderfit_mobile OWNER TO mobile_migrator`) | Runs `alembic upgrade head` (and local `python -m orderfit_mobile.provision_demo`). Owns schema `mobile`, tables, functions, and RLS policies. |
| `mobile_runtime` | Restricted login (`REVOKE ALL ON DATABASE orderfit_mobile FROM PUBLIC`, `REVOKE ALL ON SCHEMA public FROM PUBLIC`, `GRANT CONNECT ON DATABASE orderfit_mobile TO mobile_runtime`) | Used exclusively by the running API (`ORDERFIT_MOBILE_DATABASE_URL`). Receives explicit per-table/per-column grants and RLS enforcement (`set_scope(..., "business_id", ...)` via `mobile.membership`) from Alembic migrations. |

- Run `uv run --locked alembic heads` in `backend/` to identify the expected migration head for the checkout you are releasing.
- In Compose, `api` depends on `migrate` with `condition: service_completed_successfully`, so the API container never starts against an unmigrated schema and never receives `ORDERFIT_MOBILE_MIGRATION_URL`.

---

## 3. Secret Handling

1. **Generate distinct secrets per role:** Create separate URL-safe random passwords for `mobile_bootstrap`, `mobile_migrator`, and `mobile_runtime` (e.g., `python -c "import secrets; print(secrets.token_hex(24))"`).
2. **Never commit secrets:** Keep `backend/.env` and `mobile/.env.local` out of Git (both are git-ignored; `.env.example` files hold placeholder names only).
3. **Never bundle secrets in Expo:** Anything prefixed with `EXPO_PUBLIC_` is embedded in the client bundle. Applink credentials (`applicationId`, `password`) and any future AI/telco keys live **only** in server-side secret stores (`OPS-02`, `QA-05`). Incoming Applink subscriber-notification `password` fields must be redacted before logging or storage.
4. **Credential rotation:** `backend/db/init.sql` runs only when a PostgreSQL data volume is empty. Rotating passwords on an existing database requires updating the PostgreSQL role (`ALTER ROLE mobile_runtime WITH PASSWORD '...'`) in addition to updating the environment/secret store.

---

## 4. Readiness, Probes & Runtime Safeguards

Implemented in [`backend/orderfit_mobile/api/main.py`](../../backend/orderfit_mobile/api/main.py):

| Endpoint | Behavior |
|---|---|
| `GET /health` | Liveness probe. Returns HTTP `200` `{"status":"ok"}` whenever the FastAPI process responds (works even without `ORDERFIT_MOBILE_DATABASE_URL`). |
| `GET /ready` | Readiness probe. Runs `SELECT 1` via `app.state.engine`. Returns HTTP `200` `{"status":"ready"}` on success, or HTTP `503` `{"status":"unavailable"}` if `ORDERFIT_MOBILE_DATABASE_URL` is unset or `SQLAlchemyError` occurs. |

Runtime engine safeguards in `create_app`:
- `connect_timeout=2`, `statement_timeout=2000` (2 seconds), `pool_timeout=2`, `hide_parameters=True`.
- All `/api/v1/*` responses set `Cache-Control: no-store`.
- `SQLAlchemyError` is normalized to HTTP `503` (`DATABASE_UNAVAILABLE`) without leaking SQL details.

---

## 5. Mobile API Targeting

Set `EXPO_PUBLIC_DATA_MODE=live` and `EXPO_PUBLIC_API_URL` according to the client target:

| Target | `EXPO_PUBLIC_API_URL` | Notes |
|---|---|---|
| Host browser (Expo Web) | `http://127.0.0.1:8001` | Default in `mobile/.env.example`. |
| Android Studio emulator | `http://10.0.2.2:8001` | Run Metro on host; `10.0.2.2` routes to host loopback. |
| Physical phone on trusted LAN | `http://<computer-LAN-IP>:8001` | Set `ORDERFIT_MOBILE_BIND_ADDRESS=<LAN-IP>` and `ORDERFIT_MOBILE_CLIENT_HOST=<LAN-IP>` in `backend/.env`; allow inbound TCP `8001` & `8081` on the private network firewall; add Expo Web LAN origin to `ORDERFIT_MOBILE_CORS_ORIGINS` if testing web over LAN. |
| Hosted deployment | `https://<public-api-domain>` | Native apps do not require CORS; Expo Web requires the exact HTTPS origin in `ORDERFIT_MOBILE_CORS_ORIGINS`. |

---

## 6. Request-Driven Evaluation Model & When to Add a Worker

### Current Model (No Separate Worker Process)

In [`backend/orderfit_mobile/api/routes/evaluations.py`](../../backend/orderfit_mobile/api/routes/evaluations.py) and [`backend/orderfit_mobile/services/evaluations.py`](../../backend/orderfit_mobile/services/evaluations.py):
- `POST /api/v1/businesses/{business_id}/orders/{order_id}/evaluations` authenticates and checks role permissions in a short transaction, releases the session row lock, and then executes `start_and_run_evaluation(...)` **synchronously within the HTTP request lifecycle**.
- The service persists a durable `mobile.evaluation_operation` row (`OperationView`, HTTP `202`), invokes the deterministic `orderfit_mobile.engine.analyse` compute boundary in-process, persists `mobile.evaluation`, and updates the operation to `succeeded` (or `failed` on `EvaluationNonVerdictError`), deduplicated by `Idempotency-Key`.
- Sandbox execution (`POST /bundles/{bundle_id}/execute`) likewise runs synchronously in-request with durable `mobile.execution_run` persistence.
- Consequently, `backend/compose.yaml` and `backend/Dockerfile` currently run only the `api` service (plus `migrate` as an init job) and do **not** run a background worker container.

### Conditions for Adding a Dedicated Durable Worker

Add a separate PostgreSQL-backed worker process (`backend/orderfit_mobile/workflow/`) when any of the following land:
1. **Applink callbacks (`BE-04`):** `/applink/callbacks/*` routes must immediately return HTTP `200` `{"statusCode":"S1000","statusDetail":"Success"}` and enqueue durable jobs for asynchronous processing so Banglalink/Applink does not retry-storm.
2. **Scheduled reconciliation & outbound alerts (`BE-05`..`BE-07`):** Periodic `base_size` subscription sync, CaaS `UNKNOWN` status reconciliation, or outbound SMS alerts that cannot run inside user requests.
3. **Long-running compute / AI calls (`BE-09`):** When LLM extraction/explanation or heavy scenarios risk exceeding the 2s statement / HTTP gateway timeout, `POST .../evaluations` should enqueue `mobile.evaluation_operation` (`queued`) and let the worker claim and complete it while clients poll `GET /operations/{operation_id}`.
4. **Worker privilege & state rules:** A future worker must connect with a restricted runtime role (never `mobile_migrator`) and persist all state in PostgreSQL rather than local ephemeral disks.

---

## 7. Startup, Validation & Recovery Procedures

### Local Disposable Compose Startup

From the repository root (after creating `backend/.env` from `backend/.env.example` and `mobile/.env.local` from `mobile/.env.example`):

```sh
docker compose --env-file backend/.env -f backend/compose.yaml up -d --build --wait
```

To start only PostgreSQL, migrations, and the API (for host-based Expo development):

```sh
docker compose --env-file backend/.env -f backend/compose.yaml up -d --build --wait api
```

### Checking Migration Head, Readiness & Persisted Order Workflow

1. **Verify Alembic code head vs applied DB head:**
   ```sh
   cd backend
   uv run --locked alembic heads
   docker compose --env-file backend/.env -f backend/compose.yaml run --rm migrate alembic current
   ```
   Both must report the same single revision for the checkout you are releasing.

2. **Verify liveness and DB readiness:**
   ```sh
   curl -fsS http://127.0.0.1:8001/health   # {"status":"ok"}
   curl -fsS http://127.0.0.1:8001/ready    # {"status":"ready"}
   ```

3. **Validate persisted Order workflow against disposable PostgreSQL:**
   ```sh
   cd backend
   ORDERFIT_MOBILE_TEST_DOCKER=1 uv run --locked pytest -q tests/test_mobile_postgres.py
   ```
   (On Windows PowerShell: `$env:ORDERFIT_MOBILE_TEST_DOCKER="1"; uv run --locked pytest -q tests/test_mobile_postgres.py`.)
   This spins up a fresh `postgres:17-alpine` container on loopback, runs migrations `0001..0022` (`0022_mobile_order_recovery`) as `mobile_migrator`, exercises sign-in/sign-up, customer creation, order draft persistence, idempotent edit/reopen recovery, input review/confirmation, deterministic evaluation and operation resume, order-scoped bundle discovery, bundle approval with password step-up, sandbox execution recovery, cash/cheque/settlement rules, and order acceptance as `mobile_runtime`, and removes the container afterward.

4. **Provision a demo user on a local Compose DB (optional):**
   ```sh
   docker compose --env-file backend/.env -f backend/compose.yaml run --rm migrate python -m orderfit_mobile.provision_demo owner@example.com "Demo business"
   ```

### Failed-Release & Rollback Response

1. **Before any upgrade on a populated database:** Take a logical backup using `pg_dump -Fc` before running `alembic upgrade head`. **Never** run `docker compose down -v` against a database volume whose data you need to keep.
2. **If `migrate` fails before `api` starts:**
   - Compose blocks `api` startup (`service_completed_successfully`). Existing traffic is not exposed to a half-migrated schema.
   - Inspect logs: `docker compose --env-file backend/.env -f backend/compose.yaml logs migrate`.
   - If the migration failed mid-DDL or left unwanted schema state, restore the pre-upgrade `pg_dump` backup (or run a verified `alembic downgrade <previous_rev>` only if the downgrade path has been tested) and redeploy the previous known-good API image.
3. **If `api` fails `/ready` or `/health` after migration:**
   - Check `api` logs (`docker compose ... logs api`) for `ORDERFIT_MOBILE_DATABASE_URL` format, TLS errors, or missing `mobile_runtime` grants.
   - If the schema change is backward-compatible, roll back the API container to the previous image tag.
   - If the schema change is breaking, restore the pre-upgrade `pg_dump` backup and roll back the API image together.

---

## 8. Local Validation Evidence (Observed)

Executed on branch `ticket/remediation-08` (remediation baseline at Alembic head `0022_mobile_order_recovery`):
- `cd backend; uv run --locked ruff check .` → `All checks passed!`
- `cd backend; uv run --locked alembic heads` → `0022_mobile_order_recovery (head)`
- `cd backend; uv run --locked pytest -q tests/test_openapi_contract.py` → `1 passed` (all mounted `/api/v1/*` and `/applink/callbacks/*` routes and `ErrorEnvelope` contracts verified)
- `cd backend; uv run --locked pytest -q` → non-Docker unit, engine, and API suites pass (`tests/test_mobile_postgres.py` skipped without `ORDERFIT_MOBILE_TEST_DOCKER=1`)
- `cd mobile; npx tsc --noEmit` → `0` errors
- `cd mobile; node scripts/check-availability.mjs` → `Release feature availability and mock/live gating checks passed.`

**Not run in this environment (open local gate):**
- `ORDERFIT_MOBILE_TEST_DOCKER=1` (`tests/test_mobile_postgres.py`) and the local `backend/compose.yaml` stack were **not** re-run at `0022_mobile_order_recovery` because the Docker Desktop daemon is not running in this environment. (Historical baseline evidence on `ticket/15-prepare-standalone-deployment-runbook` at `0014_mobile_order_acceptance` passed `17` disposable PostgreSQL tests and Compose `/health` + `/ready` checks.)

---

## 9. Release & Hosted Checks Remaining

The following checks remain open until Docker/native/hosted environments are exercised (`OPS-01`, `OPS-02`, `SD-04`, `QA-04`, `FE-12`):
1. **Disposable PostgreSQL & Compose re-verification (`0022_mobile_order_recovery`):** Re-run `ORDERFIT_MOBILE_TEST_DOCKER=1 pytest -q tests/test_mobile_postgres.py` and `docker compose -f backend/compose.yaml` against a running Docker daemon.
2. **Native device / EAS build verification (`FE-12`):** Exercise native iOS/Android builds (via EAS or local native runner) against a live API; no physical device or EAS build has been run yet.
3. **Managed PostgreSQL provisioning & TLS (`OPS-01`):** Create dedicated `orderfit_mobile` database, `mobile_migrator`, and restricted `mobile_runtime` roles; run `alembic upgrade head` with verified TLS (`sslmode=verify-full`).
4. **Public HTTPS API with static egress IP (`OPS-01`, `SD-04`):** Deploy `backend/Dockerfile` behind HTTPS with a dedicated static egress IP allow-listed for Banglalink/Applink.
5. **Host secret store (`OPS-02`):** Configure `ORDERFIT_MOBILE_DATABASE_URL`, `ORDERFIT_MOBILE_CORS_ORIGINS`, and server-side Applink credentials without exposing `ORDERFIT_MOBILE_MIGRATION_URL` to the API runtime.
6. **Hosted readiness & live Expo verification (`FE-12`):** Verify `GET /health` (`200`), `GET /ready` (`200`), and end-to-end Expo client flows with `EXPO_PUBLIC_DATA_MODE=live` and `EXPO_PUBLIC_API_URL=https://<api-host>`.
7. **Hosted backup/restore & Limited Production Applink test (`QA-04`):** Perform a hosted `pg_dump`/`pg_restore` drill and exercise Applink callbacks/whitelisted MSISDNs once `SD-01` pricing, `SD-04` static egress IP, and Banglalink SP approval are ready.
