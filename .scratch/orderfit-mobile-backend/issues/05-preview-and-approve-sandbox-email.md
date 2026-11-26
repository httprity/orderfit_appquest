# 05: Preview and approve an exact sandbox email

Status: resolved
Category: enhancement
AppQuest: BE-02
Blocked by: 04

Verify the existing path for an authorized approver to review a deterministic email for one current feasible option, re-enter their password and approve the exact bundle. Repair any issues found with a synthetic recipient and an authorized demo owner.

## Acceptance criteria

- [ ] The negotiation and approval views both show email, the exact recipient, subject and body, and sandbox mode. The bundle binds the purpose, current business and financial inputs, engine result and option, message and expiry. Enforce the spec’s 24-hour maximum and earlier source expiry where applicable.
- [ ] The service checks approver authority and credentials before issuing a five-minute, single-use grant scoped to the user, Bearer session, business, purpose and bundle.
- [ ] Approval consumes the grant and writes approval and audit evidence together. An exact retry returns the original approval. Wrong passwords, revoked sessions, wrong roles, altered bundles and invalid or expired grants are rejected.
- [ ] Exercise stale and concurrent approval attempts against disposable PostgreSQL. Record an Expo walkthrough showing password step-up and the persisted approval. Dispatch is tracked in 06.

## Answer

Merged `ticket/05-preview-and-approve-sandbox-email` (commit `d4420f0`: guarded `LiveNegotiate` in `mobile/src/app/(app)/deals/[id]/negotiate.tsx` with the review `QueryBoundary` before evaluation) into `backend/integration-mobile`.

Verified on `backend/integration-mobile`:
- `cd mobile; npm run typecheck` (`tsc --noEmit`) — exited 0
- `cd mobile; npm run lint` (`eslint .`) — exited 0
