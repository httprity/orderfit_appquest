# OrderFit Mobile Backend

This service owns the new mobile API and PostgreSQL schema. The legacy web
service and its migrations live in [backend_legacy](../backend_legacy/).

## Start and stop the mobile stack

From the repository root, create `backend/.env` using the three keys in
[`.env.example`](.env.example). Use a different random URL-safe password for
each role, such as a value from `python -c "import secrets; print(secrets.token_hex(24))"`.
Copy [`mobile/.env.example`](../mobile/.env.example) to `mobile/.env.local` for live mode.
Keep existing passwords when reusing a local database volume.

```sh
docker compose --env-file backend/.env -f backend/compose.yaml up -d --build --wait
docker compose --env-file backend/.env -f backend/compose.yaml down
```

Run the commands from the repository root. After the first build, omit `--build`
for a quick restart. Use it again after source or dependency changes. To start
only the API and database for host-based Expo development, add `api` to the
end of the `up` command.

Open Expo Web at `http://127.0.0.1:8081`. The API is available at
`http://127.0.0.1:8001` by default. Compose initializes
the `orderfit_mobile` database in its own named volume and runs migrations before
starting the API. PostgreSQL has no published host port. Its bootstrap login
creates the non-superuser migration owner and the restricted runtime login on
first startup. The runtime login starts with database connect access. Add
feature-specific schema and table grants in the migrations that need them.

| Route | Result |
|---|---|
| `GET /health` | HTTP 200 with `{"status":"ok"}` when the API responds |
| `GET /ready` | HTTP 200 with `{"status":"ready"}` when the restricted login connects and sees the `mobile` schema, otherwise HTTP 503 with `{"status":"unavailable"}` |
| `GET /docs` | Local OpenAPI explorer |

Plain `down` removes the containers and retains PostgreSQL data. Adding `-v`
deletes the database volume. The credentials initialize a fresh
volume. Rotating credentials on a populated volume requires updating the
PostgreSQL roles as well as the environment.

## Develop

From `backend/`:

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked pytest
uv run --locked alembic heads
uv run --locked uvicorn orderfit_mobile.api.main:app --port 8001 --reload
```

The standalone API supports liveness and OpenAPI with zero configuration.
For database readiness, supply `ORDERFIT_MOBILE_DATABASE_URL` (preferred) or
`DATABASE_URL` as a `postgresql+psycopg://` URL for a restricted login on the
**dedicated mobile database**, not the legacy web database. The URL must name
`orderfit_mobile` in its path; if the dedicated database has another name,
explicitly set `ORDERFIT_MOBILE_DATABASE_NAME` to match. Unrelated URLs do not
create an engine. Neon URLs require
`sslmode=verify-full`; use a trusted root certificate. Alembic reads
`ORDERFIT_MOBILE_MIGRATION_URL` using the migration owner when upgrading.
Compose supplies each value to its corresponding process. Use verified TLS
for a remote mobile database. Compose gates startup on migration success; use
`alembic current` and `alembic heads` to verify the revision, not `/ready` alone.
Render's `RENDER=true` disables the OpenAPI and interactive docs endpoints.
Set `ORDERFIT_MOBILE_CORS_ORIGINS` (or Render's `ALLOWED_ORIGINS`) to a JSON
list of permitted browser origins, empty by default. See the [hosted smoke evidence](../docs/deployment/render.md).

The [mobile API contract](../docs/appquest/MOBILE-API.md) documents Bearer
sign-in, session restore, sign-out, customer lookup, and order drafts.
To provision an account in the local Compose mobile database after migration:

```sh
docker compose --env-file backend/.env -f backend/compose.yaml run --rm migrate python -m orderfit_mobile.provision_demo owner@example.com "Demo business"
```

The command prompts for a password. It creates a synthetic business, owner
membership, and customer. Use a dedicated local database for this command.
In live mode, the Expo Orders tab lists, saves, and reopens these drafts.
Mock mode continues to cover the full UI preview.

To run the integration checks from `backend/`, set
`ORDERFIT_MOBILE_TEST_DOCKER=1` before running `uv run --locked pytest`.
The fixture creates a fresh PostgreSQL container bound to loopback, applies
migrations, uses the restricted runtime login for API calls, and stops the
test container afterward.
