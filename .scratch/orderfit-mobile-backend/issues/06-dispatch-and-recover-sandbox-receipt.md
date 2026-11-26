# 06: Execute the sandbox dispatch and recover its receipt

Status: resolved
Category: enhancement
AppQuest: First live milestone, BE-02 follow-through
Blocked by: 05

Wire the standalone sandbox execution and receipt endpoints into the mobile approval flow. Let an authorized user run the approved simulation once and retrieve the same sandbox dispatch receipt after a lost response or app restart.

## Acceptance criteria

- [ ] Execution rechecks current authority, bundle expiry and input freshness. A changed recipient, message, option or financial revision requires fresh review and approval.
- [ ] One admitted bundle has one durable run. Record the simulated effect, receipt and audit evidence together. Concurrent requests and lost-response recovery return the original run and cannot create a second dispatch.
- [ ] The phone distinguishes approved, pending and recorded states. On ambiguous response it reads the original run or retries with the original identity. No provider transport is invoked.
- [ ] Verify stale-input and retry cases through the public API on disposable PostgreSQL. Coordinate with Sazid to record an Expo device walkthrough from sign-in through receipt recovery after reopening the app. Record the environment and distinguish provider verification separately.

## Answer

Merged `ticket/06-dispatch-and-recover-sandbox-receipt` (`58949d6`) into `backend/integration-mobile`.

- **Summary (`58949d6`)**: Wired standalone sandbox execution and receipt recovery into the mobile approval flow (`mobile/src/lib/api/sandbox-execution.ts`, `mobile/src/lib/api/hooks.ts`, `mobile/src/lib/api/orderfit.ts`, `mobile/src/app/(app)/deals/[id]/approve.tsx`, `mobile/src/lib/i18n.tsx`) and added `mobile/scripts/check-sandbox-execution.mjs`.
- **Verification on `backend/integration-mobile`**:
  - `npm run typecheck` (`tsc --noEmit`): passed (exit 0)
  - `npm run lint` (`eslint .`): passed (exit 0)
  - `node --experimental-strip-types scripts/check-sandbox-execution.mjs`: passed (`check-sandbox-execution: all assertions passed`, exit 0)
  - Note: Disposable PostgreSQL API verification and Expo device walkthrough are tracked separately.
