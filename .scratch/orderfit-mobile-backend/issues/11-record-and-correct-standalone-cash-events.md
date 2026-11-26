# 11: Record and correct standalone cash events

**What to build:** Let owners and risk officers use the Cash tab to record dated receipts, payments and obligations outside an Order, review what is expected or posted, and correct mistakes with history intact.

**Blocked by:** 08

**Status:** resolved

- [x] The Cash tab reads its timeline and events from the standalone API. Authorized users can record expected obligations and actual cash movements with explicit dates, amounts and sources.
- [x] Reuse the actual cash posting contract from 08. An exact retry records one entry, and actual cash and outstanding obligations remain distinguishable.
- [x] A correction links to the original entry and records the reason. Actual reversals are separate dated cash movements. Refreshing shows the persisted history.
- [x] Effective changes feed the existing compute boundary and invalidate stale reviews. Verify role and business scope, duplicate requests, and revised projections against disposable PostgreSQL.


## Answer

The live Cash tab reads dated expected obligations, actual postings and correction history from the standalone API. Owners and risk officers can add either entry type. Expected corrections supersede an unallocated obligation while retaining its original record. A real reversal is a separate opposite posting with a date, source and reason. A pending cheque or settlement history blocks replacement.

Integrated disposable PostgreSQL and OpenAPI checks passed (4 selected tests). They cover concurrent exact replay, owner and risk-officer authority, tenant scope, preserved correction history, linked-cheque constraints and dated reversal effects in the persisted engine series. The full backend suite before integrating ticket 09 passed 191 tests. Mobile lint and typecheck, Ruff and OpenAPI generation passed. Native Android and iOS acceptance is tracked in ticket 17.

Merged at `0507fa2a`. The Expo Web smoke test recorded a BDT 1,000 expected receivable and a separate BDT 75 actual receipt. After recording a dated reversal and reloading, the Cash screen showed both actual entries and the reversal reason.
