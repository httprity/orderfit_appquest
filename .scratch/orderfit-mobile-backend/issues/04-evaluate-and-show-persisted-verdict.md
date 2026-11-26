# 04: Evaluate a confirmed Order and show its persisted verdict

Status: ready-for-agent
Category: enhancement
AppQuest: First live milestone, EN-08 dependency
Blocked by: 03

Verify that the owner can evaluate a confirmed Order and reopen its persisted verdict, dated cash timeline, reserve shortfall and feasible counter-terms. Resolve any remaining EN-08 contract gaps with Samprity and Tayeb.

## Acceptance criteria

- [ ] The single compute boundary evaluates the immutable snapshot and persists the engine version, snapshot identity, result, cash series and options. The phone presents the as-offered result and eligible counter-terms using server-supplied values.
- [ ] The app distinguishes review findings and technical operation states from financial verdicts. Unsupported or bounded analysis failures cannot be recorded as a financial decline.
- [ ] Lost responses and retries recover the same durable operation and result. An input change during work prevents a superseded result from becoming current. Restarting the app reads the saved result.
- [ ] Exercise the agreed workload and interrupted-request recovery. Keep request-driven evaluation while its runtime is bounded and safely recoverable. Add a worker if those checks show it is required.
- [ ] A public API test against disposable PostgreSQL matches an accepted engine reference case. Cover stale inputs and timeout recovery, verify the generated result types and demonstrate the readback in Expo.
