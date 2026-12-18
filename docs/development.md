# Development

OrderFit uses the [Expo app](../mobile/README.md) for iOS and Android and the
[FastAPI service](../backend/README.md) with a dedicated PostgreSQL database.
Use Node.js 24, Python 3.12, and the committed npm and uv lockfiles.

## Local setup

Follow the [mobile stack setup](../backend/README.md#start-and-stop-the-mobile-stack)
to start the API, PostgreSQL, and Metro with Compose. The [Expo guide](../mobile/README.md#run)
covers mock mode, host development, and native simulator or device networking.
Use the sanitized environment templates for each project. Only public app settings
belong in `EXPO_PUBLIC_*`.

## Verification

From `backend/`:

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked pytest -q
uv run --locked alembic heads
```

Set `ORDERFIT_MOBILE_TEST_DOCKER=1` to enable the PostgreSQL integration tests. The
fixtures start disposable containers using generated test credentials.
If local PostgreSQL server tools are on `PATH`, set `ORDERFIT_MOBILE_TEST_NATIVE=1`
instead. Each fixture starts a temporary cluster on a loopback port, applies the
usual migrations, uses the restricted runtime role, and removes its cluster.

From `mobile/`:

```sh
npm ci
npm run lint
npm run typecheck
npx expo install --check
npx expo export --platform all
```

The exports contain web, iOS and Android bundles. Use a device or emulator for native
acceptance. The [CI workflow](../.github/workflows/ci.yml) lists the client checks.

### Browser regression tests

Use a disposable loopback PostgreSQL database. Initialize it with
`backend/db/init.sql` and migrate to the current Alembic head as
`mobile_migrator`. In a separate API shell, set `ORDERFIT_MOBILE_DATABASE_URL`
to the `mobile_runtime` connection and leave the migration credential unset.
Set `ORDERFIT_MOBILE_CORS_ORIGINS` to `["http://127.0.0.1:4173"]` and
`ORDERFIT_E2E_MAIL=1`. From `backend/`, run
`uv run --locked python tests/e2e_api.py`. The wrapper binds to loopback and
captures mail for synthetic `example.test` accounts in memory.

From `mobile/`, set `EXPO_PUBLIC_DATA_MODE=live` and leave
`EXPO_PUBLIC_API_URL` unset for the browser suite. `serve-e2e.mjs` proxies
same-origin `/api/*` requests to the loopback API, matching the production
browser session boundary. Then run:

```sh
npm ci
npx expo export --platform web
npx playwright install chromium firefox webkit
npm run test:e2e
```

Run each full suite against a fresh disposable database so previous synthetic
registrations do not consume the signup rate limit. Add `-- --project=chromium`
to run the Chromium project alone.

### Financial reference and task tracker

From the repository root:

```sh
python scripts/tasks.py check
python docs/architecture/orderfit/fixtures/reference_engine.py --check
python docs/architecture/orderfit/fixtures/selftest.py
```
