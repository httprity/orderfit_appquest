# OrderFit Mobile Backend

This service owns the mobile API and dedicated PostgreSQL schema.

## Start and stop the mobile stack

From the repository root, create `backend/.env` using the three keys in
[`.env.example`](.env.example). Use a different random URL-safe password for
each role, such as a value from `python -c "import secrets; print(secrets.token_hex(24))"`.
Copy [`mobile/.env.example`](../mobile/.env.example) to `mobile/.env.local` for live mode.
Keep existing passwords when reusing a local database volume.

For the read-only Applink connectivity check, set `APPLINK_APP_ID`, `APPLINK_PASSWORD`
and `APPLINK_SUBSCRIPTION_QUERY_BASE_URL` in `backend/.env`. Run from the repository root:

```sh
docker compose --env-file backend/.env -f backend/compose.yaml run --build --rm --no-deps -T api python -m orderfit_mobile.applink.smoke --expected-app-id YOUR_PORTAL_APP_ID
```

Use the intended application ID from the Applink portal as `YOUR_PORTAL_APP_ID`.
The command prints a sanitized result and exits successfully only on `S1000`.
For hosted acceptance, run the module inside the intended mobile backend runtime with its
server-side secrets. `E1303` indicates that the runtime egress needs to be allow-listed.

```sh
docker compose --env-file backend/.env -f backend/compose.yaml up -d --build --wait
docker compose --env-file backend/.env -f backend/compose.yaml down
```

Run the commands from the repository root. After the first build, omit `--build`
for a quick restart. Use it again after source or dependency changes. To start
only the API and database for host-based Expo development, add `api` to the
end of the `up` command.

Connect a native Expo client to Metro on port 8081. The API is available at
`http://127.0.0.1:8001` by default. Compose initializes
the `orderfit_mobile` database in its own named volume and runs migrations before
starting the API. PostgreSQL has no published host port. Its bootstrap login
creates the non-superuser migration owner and the restricted runtime login on
first startup. The runtime login starts with database connect access. Add
feature-specific schema and table grants in the migrations that need them.

| Route | Result |
|---|---|
| `GET /health` | HTTP 200 with `{"status":"ok"}` when the API responds |
| `GET /ready` | HTTP 200 with `{"status":"ready"}` after a database round trip, or HTTP 503 with `{"status":"unavailable"}` |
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
For database readiness, supply `ORDERFIT_MOBILE_DATABASE_URL` as a
`postgresql+psycopg://` URL for a restricted mobile login. Alembic reads
`ORDERFIT_MOBILE_MIGRATION_URL` using the migration owner when upgrading.
Compose supplies each value to its corresponding process. Use verified TLS
for a remote mobile database. The health check queries connectivity and Compose
gates startup on migration success.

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

To verify live what-if in the app, set `ORDERFIT_MOBILE_AI_MODE=live`, the API
key, and the provider's model ID in `backend/.env`. Compose defaults the base
URL to the OpenAI API and accepts a configured OpenAI-compatible base URL.
Recreate the API container, then run a what-if preview against a confirmed
order and check that the comparison displays **AI live**. The default template
mode makes no provider calls.

To run the integration checks from `backend/`, set
`ORDERFIT_MOBILE_TEST_DOCKER=1` before running `uv run --locked pytest`.
The fixture creates a fresh PostgreSQL container bound to loopback, applies
migrations, uses the restricted runtime login for API calls, and stops the
test container afterward.

For configuration names, role separation, secret handling, request-driven
evaluation boundaries, rollback procedures, and remaining hosted checks, see the
[standalone deployment runbook](../docs/appquest/DEPLOYMENT-RUNBOOK.md).

## Account recovery mail

Recovery is disabled by default. Set the five `ORDERFIT_MOBILE_ACCOUNT_MAIL_*`
settings from [.env.example](.env.example) only after validating the sender with
Resend. Set `ORIGIN` to the exact HTTPS Expo web origin. Use a stable high-entropy
`TOKEN_KEY` shared across API workers and keep it in the runtime secret store.
Changing that key invalidates pending link resolution and admission fingerprints.
If delivery fails, disable account mail, preserve the database, and consult the
[release recovery procedure](../docs/deployment/ec2.md#restore-service).
Use the [local browser fixture](../docs/development.md#browser-regression-tests)
to test with a synthetic mailbox. [Mobile recovery contract](../docs/contracts/mobile-account-recovery-v1.md)
