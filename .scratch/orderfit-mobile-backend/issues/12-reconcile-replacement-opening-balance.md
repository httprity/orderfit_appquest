# 12: Reconcile a replacement opening balance

**What to build:** Let owners and risk officers replace a dated opening cash balance and review which earlier cash postings the balance already includes.

**Blocked by:** 11

**Status:** ready-for-agent

- [ ] The app records an explicit start-of-day cutoff and balance evidence. It surfaces uncertain prior postings for reconciliation before the replacement balance can support an evaluation.
- [ ] Previously included cash is counted once. Earlier postings remain in history, and outstanding receivables and payables carry forward separately. Verify entries immediately before, on and after the cutoff.
- [ ] Reconciliation and the new balance are versioned together. Reject stale and unauthorized writes and require fresh review for affected Orders.
- [ ] Demonstrate in the app and through disposable PostgreSQL that an earlier partial receipt included in the balance is counted once, and the remaining receivable still appears.
