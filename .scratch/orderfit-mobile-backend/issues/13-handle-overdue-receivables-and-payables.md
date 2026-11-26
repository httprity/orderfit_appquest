# 13: Handle overdue receivables and payables

**What to build:** Show owners overdue balances and let authorized users record revised expected dates while preserving the original terms.

**Blocked by:** 11

**Status:** resolved

- [x] Cash and Order review show the original due date and outstanding amount. Forecast an overdue receivable only after an authorized user records an explicit revised expected date.
- [x] Forecast an overdue payable as immediately due until an agreed later date is recorded. Show the immediate funding assumption in review and keep the payable open until settlement.
- [x] Date revisions preserve prior evidence and invalidate evaluations that relied on the previous forecast. Verify due-date boundaries, partial settlements and a revised date against the existing compute boundary.

## Answer

Migration `0020_mobile_obligation_dates` adds append-only forecast date revisions with a reason, revision check and actor evidence. The original due date and outstanding principal remain visible. Disposable PostgreSQL verified the revised dates in the persisted evaluation series, including the residual after partial settlement and the immediate-payable assumption. Expo Web showed the original due date, revised expected date and BDT 375 remaining on the synthetic receivable.

Order review uses the later of the Bangladesh business date and the Order date and stores it with the confirmation. A dated projection crossing its forecast date requires a fresh review before new evaluations or actions. Historical snapshots retain their evidence and replay behavior. The complete backend suite passed 196 tests with disposable PostgreSQL, including backdated Orders and date rollover.
