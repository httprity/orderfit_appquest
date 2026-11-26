# 09: Track cheque clearance and dishonour

Status: ready-for-agent
Category: enhancement
AppQuest: BE-10, cheque slice
Blocked by: 08; Samprity’s EN-07 cheque-dishonour contract and reference case

Let finance operators track a cheque against its receivable from receipt through deposit and clearance or dishonour. Show how the resulting dated cash events change the business’s financial inputs.

## Acceptance criteria

- [ ] The API, forward migration and mobile view record received, deposited, cleared and dishonoured states and their history. Define allowed transitions, permissions and correction behavior with Tayeb and Samprity.
- [ ] Received and deposited remain pending. Clearing posts one confirmed receipt at the actual effective date. Dishonour removes or delays the named expected receipt according to EN-07 and includes a recorded charge where applicable. Expose corrections to a previously posted receipt only when the reversal contract is defined.
- [ ] State, affected cash events and audit evidence change atomically. Invalid and concurrent transitions are tested. Retries cannot duplicate a receipt, charge or adjustment, and an effective cash change invalidates affected reviews.
- [ ] Verify the transitions against disposable PostgreSQL and assert the EN-07 reference result for the linked cash event. Demonstrate the persisted status in the Cash view and record the routes, migration and tests as BE-10 evidence.
