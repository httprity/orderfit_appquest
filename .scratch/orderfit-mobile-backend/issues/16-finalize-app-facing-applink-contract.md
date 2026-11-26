# 16: Finalize the app-facing Applink contract

**What to build:** Agree with the integration owner on what the mobile app can request and what it can tell a user about a pending or completed Applink action.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Review with the integration owner the proposed endpoint shapes, roles, consent text and pricing requirements, OTP expiry, errors and request replay behavior. Resolve or explicitly gate unsettled terms.
- [x] Define subscription entitlement and charge settlement evidence, how pending and unknown outcomes are shown, and how callbacks and reconciliation change those outcomes. Keep OrderFit sign-in and sandbox order authority separate.
- [x] Record the agreed app-facing contract and representative response examples for the proposal and future implementation. Provider calls and Limited Production evidence remain in the integration phase.

## Answer

Merged `ticket/16-finalize-app-facing-applink-contract` (`0767bea`) into `backend/integration-mobile`.

- **Summary (`0767bea`):** Finalized the app-facing Applink contract in `docs/appquest/APPLINK-INTEGRATION.md` (endpoint shapes, role/permission boundaries, consent & pricing requirements, OTP expiry, error/replay behavior, subscription entitlement and charge settlement evidence, pending/unknown outcome presentation, callback/reconciliation state transitions, and representative response examples) and aligned `mobile/src/lib/api/applink.ts`.
- **Verification:** `cd mobile; npm run typecheck` (`tsc --noEmit`) and `npm run lint` (`eslint .`) both exited with code `0` on `backend/integration-mobile`.
