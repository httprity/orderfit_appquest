# 07: Reconcile cheques that clear after cancellation

**What to build:** Let a finance operator review a pending cheque during cancellation and reconcile any later bank movement without reinstating the cancelled receivable. See the [integration spec](../spec.md).

**Blocked by:** [04: Record a full cancellation and update Cash](04-record-full-cancellation.md).

**Status:** ready-for-agent

Category: enhancement

- [ ] Show pending cheques for review during cancellation and preserve their original history. The extinguished receivable remains non-collectible.
- [ ] Record a later bank credit once as actual cash and flag it for reconciliation without allocating it to the extinguished amount or issuing an automatic refund. Preserve a later return as a dated actual debit.
- [ ] Exercise cancellation, late clearance, and reconciliation in the app. Through the mobile API and disposable PostgreSQL, verify ledger movements, Cash status, and the effect on a later persisted evaluation.
- [ ] Verify a competing cheque transition and cancellation, along with exact retry behavior, so allocation, audit evidence, and financial revision remain consistent.
