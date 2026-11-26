# 09: Track cheque clearance and dishonour

Status: ready-for-agent
Category: enhancement
AppQuest: BE-10, cheque slice
Blocked by: 08. Use the existing EN-07 handoff and reference case.

Let finance operators track a cheque against its receivable from receipt through deposit and clearance or dishonour. Show how the resulting dated cash events change the business’s financial inputs.

## Acceptance criteria

- [ ] Owners and risk officers record received, deposited, cleared and dishonoured states and can read their history in Cash. Agree valid transitions and the confirmed-input mapping with Tayeb and Samprity.
- [ ] Received and deposited remain pending. Clearance posts cash once at its actual effective date. Dishonour before clearance removes the named expected cheque inflow and leaves the unpaid amount outstanding. A bank reversal after clearance records the actual dated debit. Fees and scheduled recoveries require explicit evidence.
- [ ] A pending cheque and replacement payment share the same receivable. If both clear, preserve both cash movements, allocate only up to the outstanding principal, and flag the excess for reconciliation.
- [ ] State, affected cash events and audit evidence change atomically. Invalid and concurrent transitions are tested. Retries cannot duplicate a receipt, charge or adjustment, and an effective cash change invalidates affected reviews.
- [ ] Verify the transitions against disposable PostgreSQL and assert the EN-07 reference result for the linked cash event. Demonstrate the persisted status in the Cash view and record the routes, migration and tests as BE-10 evidence.
