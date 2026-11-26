# 02: Publish the mobile API inventory and generated types

Status: resolved
Category: enhancement
AppQuest: BE-11
Blocked by: 01 for final verification. The inventory and generation audit can begin in parallel.

Give Tayeb a reproducible contract for the standalone service and a complete inventory of the calls the mobile app currently makes. Reconcile the existing inventory and generated declarations with the actual mounted routes and their consumers.

## Acceptance criteria

- [ ] Every current OrderFit client call has a corresponding mounted standalone operation or an explicit missing entry. Identify screens that still use legacy bindings and distinguish mock-only capabilities.
- [ ] Regenerate the mobile-consumed TypeScript declarations from standalone OpenAPI using documented, repeatable commands. Repeating generation reproduces the checked-in output.
- [ ] Shared routes document request and response types, money units, dates, nullability, errors, permissions and write retry behavior. Tayeb reviews the contract and the consumer typecheck passes.
- [ ] The session and draft screens use the standalone contract. Update the inventory and generated declarations in the same change as each newly available or changed endpoint. EN-08 governs the evaluation contract.

## Answer

Merged `ticket/02-publish-mobile-api-inventory-and-types` into `backend/integration-mobile`. Reconciled `docs/appquest/MOBILE-API.md` with the mounted standalone routes and generated TypeScript declarations, and updated `backend/tests/test_openapi_contract.py` to enforce contract parity. Verified on `backend/integration-mobile` with `uv run --locked ruff check .` (passed), `uv run --locked pytest -q tests/test_openapi_contract.py` (1 passed), `npm run typecheck` (passed), and `npm run lint` (passed).
