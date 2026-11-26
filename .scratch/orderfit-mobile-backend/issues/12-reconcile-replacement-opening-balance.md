# 12: Reconcile a replacement opening balance

**What to build:** Let owners and risk officers replace a dated opening cash balance and review which earlier cash postings the balance already includes.

**Blocked by:** 11

**Status:** resolved

- [x] The app records an explicit start-of-day cutoff and balance evidence. It surfaces uncertain prior postings for reconciliation before the replacement balance can support an evaluation.
- [x] Previously included cash is counted once. Earlier postings remain in history, and outstanding receivables and payables carry forward separately. Verify entries immediately before, on and after the cutoff.
- [x] Reconciliation and the new balance are versioned together. Reject stale and unauthorized writes and require fresh review for affected Orders.
- [x] Demonstrate in the app and through disposable PostgreSQL that an earlier partial receipt included in the balance is counted once, and the remaining receivable still appears.

## Answer

Migration `0019_mobile_opening_balance` saves immutable opening-balance evidence and pre-cutoff posting decisions. Changing the balance or its decisions invalidates affected Order inputs. A late posting dated before the cutoff blocks fresh confirmation until reconciled. Cash Settings retains the reported balance and Order review shows the amount used for evaluation.

Expo Web live against disposable PostgreSQL recorded a BDT 125 partial receipt on a BDT 500 receivable. Cash Settings required a disposition before saving the replacement balance of BDT 1,125. After selecting **Already in balance**, Cash still showed the receipt in history and BDT 375 outstanding. The PostgreSQL test verified the amounts on and after the cutoff in the persisted engine series, stale and unauthorized writes, and reopening reconciliation for a late prior posting. The full backend suite passed 196 tests.
