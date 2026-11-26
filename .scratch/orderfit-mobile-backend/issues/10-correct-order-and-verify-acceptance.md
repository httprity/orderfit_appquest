# 10: Correct an order and verify safe acceptance

**What to build:** Let a user correct a saved Order before acceptance, confirm the revised inputs and see a fresh verdict. Verify that acceptance of current, safe original terms becomes part of the next Order’s cash baseline.

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] Authorized preparers can correct a draft or return an unaccepted confirmed Order to review. Keep the prior confirmation, evaluation and approval as historical evidence.
- [ ] Stale evaluations and approvals cannot authorize acceptance or dispatch. The app prompts for fresh review when a revision conflicts.
- [ ] Owners and risk officers can accept a current evaluation that supports safe original terms. Concurrent and ambiguous retries produce one acceptance and one set of scheduled cash flows.
- [ ] Verify through the app and disposable PostgreSQL that the next Order’s evaluation includes the accepted receivable and any payable on their scheduled dates. Acceptance of negotiated terms remains follow-on work.
