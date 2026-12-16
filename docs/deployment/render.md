# Mobile API on Render

## 0. Intended AppQuest mobile deployment (blueprint aligned 28 Nov 2026)

This table describes the **intended** git Blueprint. A read-only diagnosis on
28 Nov 2026 is in section 0.1. `/ready` is still not 200, and the deployed git
SHA is still not visible.

| Item | Value |
|---|---|
| Public URL | https://orderfit-api.onrender.com |
| Liveness | `GET /health` → `{"status":"ok"}` when the process is up (free tier may cold-start) |
| Readiness | `GET /ready` → `{"status":"ready"}` only with a working `mobile_runtime` URL and schema `mobile`; otherwise `503 {"status":"unavailable"}` |
| API docs | Hidden when `RENDER=true` (`/docs`, `/openapi.json` → 404) |
| Render service | `orderfit-api`, Docker, Free plan, Singapore, branch `main` |
| Blueprint build | `./backend/Dockerfile`, context `./backend`, `uvicorn orderfit_mobile.api.main:app` on `$PORT` |
| Blueprint health check | `/ready` |
| Database (intended) | Neon `orderfit_mobile` with `mobile_migrator` (operator) and `mobile_runtime` (API) |
| Migration secret | `ORDERFIT_MOBILE_MIGRATION_URL` / legacy `DATABASE_URL_DIRECT` **never** on the web service |
| Outbound IPs | Shared Render Singapore ranges unless a Dedicated IP add-on is purchased (`OPS-01` / `SD-04` still open) |

Dashboard secrets the Blueprint expects (names only): `ORDERFIT_MOBILE_DATABASE_URL`,
`ORDERFIT_MOBILE_CORS_ORIGINS`, Applink `APPLINK_*` credentials and endpoint URLs,
and a non-empty `APPLINK_ALLOWED_SOURCE_IPS`. Optional: `ORDERFIT_MOBILE_AI_API_KEY`
when AI mode is not `template`.

Schema changes (operator shell, never on the web service):

```text
cd backend
export ORDERFIT_MOBILE_MIGRATION_URL='postgresql+psycopg://mobile_migrator:...@<neon-direct>/orderfit_mobile?sslmode=verify-full&sslrootcert=system'
uv run --locked alembic upgrade 0044_mobile_account_recovery
unset ORDERFIT_MOBILE_MIGRATION_URL
```

Applink callbacks are mounted at `/applink/callbacks/*` on the mobile API. Register
them with Banglalink only after allow-listed egress and non-empty source IPs are
confirmed.

## 0.1 Read-only readiness diagnosis (28 Nov 2026)

Public GET only, no dashboard token. Times are Asia/Dhaka.

| Probe | Result |
|---|---|
| `GET /health` | 200 `{"status":"ok"}` |
| `GET /ready` | 503 `{"status":"unavailable"}` |
| Deployed git SHA | Not in response headers. Unverified |
| Render env var list | Not readable in this session (no Render API credential) |

The database URL supplied for this session was opened read-only and was not written back. It is the wrong runtime target for the mobile API:

| Property | Supplied URL |
|---|---|
| Database name | `orderfit` (legacy), not `orderfit_mobile` |
| Login | `orderfit_owner` |
| Host | Neon **pooler** |
| `sslmode` | `require`, not `verify-full` |

`backend/orderfit_mobile/config.py` drops a URL whose database name is not `orderfit_mobile` and never opens a pool. With no engine, `GET /ready` returns 503 before the privilege query runs. That matches the public body. It does **not** prove the Render service stores this exact URL; it is the URL supplied as `DATABASE_URL` for this session.

If that owner login were used anyway, the readiness predicate in `api/main.py` would still fail: the role is privileged (`rolbypassrls`, `rolcreaterole`, `rolcreatedb`) and is a member of the database owner.

A second read-only connection, same owner login, database name `orderfit_mobile` (no writes, no migration):

| Check | Result |
|---|---|
| Schema `mobile` | Present (32 tables) |
| `public.alembic_version` | `0021_mobile_applink` |
| Repository head | `0030_mobile_decision_reports` |
| Revision `0026_mobile_cancellation_corrections` | Not applied |
| Legacy database `orderfit` | `public` only, alembic `0025_admin_read_isolation`, no `mobile` schema |
| `mobile_runtime` vs the ready predicate | Schema present, not privileged, not a member of the database owner |
| `mobile_migrator` | Member of the database owner. Must not be the API login |

`OPS-01` stays open until all of the following are true: the web service uses `ORDERFIT_MOBILE_DATABASE_URL` for `mobile_runtime` on `orderfit_mobile` with `sslmode=verify-full`, an operator (not the web service) has upgraded with `ORDERFIT_MOBILE_MIGRATION_URL` as `mobile_migrator` on the **direct** host, `GET /ready` returns 200, and the deployed SHA is recorded. Do not put the owner URL on the web service.

### Credential handling (not executed)

The owner database password and an Applink secret were pasted into a chat transcript on 28 Nov 2026. Neither value is in the git tree (`orderfit_owner` does not appear in history). `.env.example` files contain names only. Rotation was **not** performed.

Stop here. Proposed change, pending a separate approval:

1. Rotate the Neon owner password and the Applink password in their own consoles.
2. Update only the secret stores that still hold the old values. Do not commit them. Do not set `EXPO_PUBLIC_*` to them.
3. Leave the web service on a `mobile_runtime` URL, never the owner URL.
4. Rollback: keep the previous secret in a password manager until `GET /ready` is 200 on the new runtime URL, then discard the old secret.

Verification after approval: `GET /health` and `GET /ready` only. Abort if `/ready` is not 200 or if any log line contains a password. No Applink call is part of this change.

The [original Render runbook](https://github.com/httprity/orderfit_appquest/blob/ad3ab4634fd9d395dded84f931440855d8a17c09/docs/deployment/render.md) records pre-mobile deployment evidence.
