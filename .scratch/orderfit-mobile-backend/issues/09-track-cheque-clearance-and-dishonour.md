# 09: Track cheque clearance and dishonour

Status: claimed
Category: enhancement
AppQuest: BE-10, cheque slice
Blocked by: 08. Use the existing EN-07 handoff and reference case.

Let finance operators track a cheque against its receivable from receipt through deposit and clearance or dishonour. Show how the resulting dated cash events change the business’s financial inputs.

## Acceptance criteria

- [ ] Owners and risk officers record received, deposited, cleared and dishonoured states and can read their history in Cash. Agree valid transitions and the confirmed-input mapping with Tayeb and Samprity.
- [x] Received and deposited remain pending. Clearance posts cash once at its actual effective date. Dishonour before clearance removes the named expected cheque inflow and leaves the unpaid amount outstanding. A bank reversal after clearance records the actual dated debit. Fees and scheduled recoveries require explicit evidence.
- [x] A pending cheque and replacement payment share the same receivable. If both clear, preserve both cash movements, allocate only up to the outstanding principal, and flag the excess for reconciliation.
- [x] State, affected cash events and audit evidence change atomically. Invalid and concurrent transitions are tested. Retries cannot duplicate a receipt, charge or adjustment, and an effective cash change invalidates affected reviews.
- [x] Verify the transitions against disposable PostgreSQL and assert the EN-07 reference result for the linked cash event. Demonstrate the persisted status in the Cash view and record the routes, migration and tests as BE-10 evidence.

## Implementation evidence

- Migration `0017_mobile_cheques` adds tenant-scoped cheque identities and append-only status evidence, with owner and risk officer writes through the restricted runtime role. Clearance, replacement, reversal, and documented fees use the shared cash ledger.
- Cash reads back the saved history and reconciliation balance. Operators can record receipt, deposit, clearance, dishonour, a bank fee, and actual replacement payments. A replacement payment and cheque both preserve their actual movement in either order.
- Confirmed snapshots feed named pre-clearance removals and actual reversals to the EN-07 engine. The D1 PostgreSQL API test checks the hand-calculated baseline trough of BDT 599,500.00. The separate lifecycle test verifies concurrency, exact replay, untouched outstanding balance before clearance and partial allocation when the actual credit exceeds principal.
- Verified on disposable PostgreSQL through the restricted runtime role. The combined PostgreSQL, OpenAPI and EN-07 suite passed 66 tests. Ruff, TypeScript and ESLint passed.
- Samprity's engine mapping follows the checked-in EN-07/BE-10 handoff. Tayeb's signoff remains pending.
- An explicitly dated replacement cash expectation can use a new active obligation revision. A superseded prior obligation must leave the forecast, and its old cheque history stays linked to the original obligation ID.
- Integrated at `c2bd060f`. Re-ran the PostgreSQL, OpenAPI and EN-07 suite on integration with 66 passing tests.
- On `0507fa2a`, used Expo Web in live mode with a disposable standalone database. Recorded a BDT 400 received, deposited and cleared cheque against a BDT 1,000 synthetic receivable. After reloading and signing in, Cash showed all three dates, one clearance posting and BDT 600 remaining.
