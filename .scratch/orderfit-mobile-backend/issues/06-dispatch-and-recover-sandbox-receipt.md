# 06: Execute the sandbox dispatch and recover its receipt

Status: ready-for-agent
Category: enhancement
AppQuest: First live milestone, BE-02 follow-through
Blocked by: 05

Wire the standalone sandbox execution and receipt endpoints into the mobile approval flow. Let an authorized user run the approved simulation once and retrieve the same sandbox dispatch receipt after a lost response or app restart.

## Acceptance criteria

- [ ] Execution rechecks current authority, bundle expiry and input freshness. A changed recipient, message, option or financial revision requires fresh review and approval.
- [ ] One admitted bundle has one durable run. Record the simulated effect, receipt and audit evidence together. Concurrent requests and lost-response recovery return the original run and cannot create a second dispatch.
- [ ] The phone distinguishes approved, pending and recorded states. On ambiguous response it reads the original run or retries with the original identity. No provider transport is invoked.
- [ ] Verify stale-input and retry cases through the public API on disposable PostgreSQL. Coordinate with Sazid to record an Expo device walkthrough from sign-in through receipt recovery after reopening the app. Record the environment and distinguish provider verification separately.
