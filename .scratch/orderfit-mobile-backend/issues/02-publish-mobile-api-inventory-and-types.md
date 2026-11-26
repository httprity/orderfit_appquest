# 02: Publish the mobile API inventory and generated types

Status: ready-for-agent
Category: enhancement
AppQuest: BE-11
Blocked by: 01 for final verification. The inventory and generation audit can begin in parallel.

Give Tayeb a reproducible contract for the standalone service and a complete inventory of the calls the mobile app currently makes. Reconcile the existing inventory and generated declarations with the actual mounted routes and their consumers.

## Acceptance criteria

- [ ] Every current OrderFit client call has a corresponding mounted standalone operation or an explicit missing entry. Identify screens that still use legacy bindings and distinguish mock-only capabilities.
- [ ] Regenerate the mobile-consumed TypeScript declarations from standalone OpenAPI using documented, repeatable commands. Repeating generation reproduces the checked-in output.
- [ ] Shared routes document request and response types, money units, dates, nullability, errors, permissions and write retry behavior. Tayeb reviews the contract and the consumer typecheck passes.
- [ ] The session and draft screens use the standalone contract. Newly available endpoints update the inventory and generated declarations in the same change. EN-08 governs the evaluation contract when that slice lands.
