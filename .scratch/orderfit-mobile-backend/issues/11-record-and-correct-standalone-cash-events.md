# 11: Record and correct standalone cash events

**What to build:** Let owners and risk officers use the Cash tab to record dated receipts, payments and obligations outside an Order, review what is expected or posted, and correct mistakes with history intact.

**Blocked by:** 08

**Status:** ready-for-agent

- [ ] The Cash tab reads its timeline and events from the standalone API. Authorized users can record expected obligations and actual cash movements with explicit dates, amounts and sources.
- [ ] Reuse the actual cash posting contract from 08. An exact retry records one entry, and actual cash and outstanding obligations remain distinguishable.
- [ ] A correction links to the original entry and records the reason. Actual reversals are separate dated cash movements. Refreshing shows the persisted history.
- [ ] Effective changes feed the existing compute boundary and invalidate stale reviews. Verify role and business scope, duplicate requests, and revised projections against disposable PostgreSQL.
