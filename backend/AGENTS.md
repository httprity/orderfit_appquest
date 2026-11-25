# OrderFit mobile backend instructions

Use Python 3.12, the committed uv lock, FastAPI, Pydantic, SQLAlchemy Core,
psycopg and manual Alembic migrations. See [setup](README.md) and the
[AppQuest system design](../docs/appquest/SYSTEM-DESIGN.md).

- Keep runtime and migration configuration distinct. Use only a database
  provisioned for the mobile app. Treat the legacy backend as reference code for
  deliberate ports and evaluate each port against the mobile contract.
- Add routes, services and persistence together with their first use case.
  Validate typed request/response contracts at the HTTP boundary, enforce
  authorization and freshness on the server, and give transactions to services.
- Create schema changes explicitly in Alembic. Define runtime grants per feature,
  tenant boundaries and RLS alongside tables. Test with disposable PostgreSQL and
  the restricted runtime login.
- Keep the financial engine deterministic and provider-free. Use the reference
  calculator fixtures and preserve reviewed inputs, revisions, and human approval.
- Keep telco and AI credentials and callbacks on server-side adapters. Exercise
  provider flows with mocks in ordinary tests.
