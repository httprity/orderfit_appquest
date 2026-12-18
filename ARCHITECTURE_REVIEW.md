# Architecture review

The supported application is a modular monolith. Expo owns navigation, user
input and presentation. FastAPI validates wire contracts. Services own business
transactions and PostgreSQL owns invariants and tenant isolation. The financial
engine remains deterministic and provider-free. Applink, AI and recovery mail
have separate adapters and lifecycle settings.

- **Keep the calculation boundary.** The change adds buyer display fields to
  read projections. Customer labels are excluded from canonical snapshots.
  Evaluation series reads select the requested stored series without moving
  computation into the app or changing expected outputs.
- **Keep session and tenant authorization on the request.** The restricted
  database role and transaction-local scopes remain authoritative. Query caches
  are scoped to the active business and cleared on identity or business change.
  Native sessions keep the existing Bearer contract. Web sessions use the
  browser-only HttpOnly cookie and CSRF boundary, with Vercel proxying `/api/*`
  on the app origin so the browser does not depend on third-party cookies.
- **Share an interface where behavior is shared.** Registers use one search
  input and one pagination state handler. The same buyer picker serves new and
  edited orders. Mock-only display lookups stay with the fixture consumers.
- **Keep provider delivery outside interactive requests.** Account recovery uses
  a bounded PostgreSQL-backed mail queue and a configured sender. The browser
  test fixture injects a loopback mailbox. This fits the existing deployment
  and makes transient delivery failures observable without another service.
- **Leave financial transactions explicit.** Core order, settlement and
  cancellation modules remain large because they coordinate version checks,
  recorded evidence and transaction boundaries. Future extractions can target
  cancellation screen state and view formatting with workflow-level coverage.

The development and AppQuest contracts are current sources for the mobile
API. The historical web service, passkey design and legacy browser routes
remain separate from the standalone mobile API. [Mobile API](docs/appquest/MOBILE-API.md)
[Architecture references](docs/architecture/orderfit/README.md)
