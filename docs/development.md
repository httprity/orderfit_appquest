# Development

OrderFit uses the [Expo app](../mobile/README.md) for iOS and Android and the
[FastAPI service](../backend/README.md) with a dedicated PostgreSQL database.
Use Node.js 22.13 or newer, Python 3.12, and the committed npm and uv lockfiles.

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

From `mobile/`:

```sh
npm ci
npm run lint
npm run typecheck
npx expo install --check
npx expo export --platform all
```

The exports contain iOS and Android bundles. Use a device or emulator for native
acceptance. The [CI workflow](../.github/workflows/ci.yml) lists the client checks.

From the repository root:

```sh
python scripts/tasks.py check
python docs/architecture/orderfit/fixtures/reference_engine.py --check
python docs/architecture/orderfit/fixtures/selftest.py
```
