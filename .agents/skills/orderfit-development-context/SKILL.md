# OrderFit development context

Start with the [development guide](../../../docs/development.md) and the scoped
instructions in `mobile/AGENTS.md` or `backend/AGENTS.md`. Check the current branch,
HEAD, and working tree before relying on historical reports.

- `mobile/` is the Expo iOS and Android app. Its clients use Bearer authentication and idempotency keys.
- `backend/` is the FastAPI service, deterministic financial engine, Applink integration, and dedicated PostgreSQL migrations.
- Read the [mobile API contract](../../../docs/appquest/MOBILE-API.md), [system design](../../../docs/appquest/SYSTEM-DESIGN.md), and [task registry](../../../docs/appquest/tasks.json) before changing an integration.
- Use the committed lockfiles, disposable databases for destructive tests, and synthetic inputs in the test suites. Hosted acceptance requires a separate run against the intended target.
