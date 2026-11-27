# 01: Stress-test unpaid accepted-order receivables

**What to build:** Let an owner see whether a later order can cover its bills when an earlier customer pays late. Use the [integration spec](../spec.md) for the agreed forecast rules.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

Category: bug

- [ ] Derive expected certainty for outstanding incoming amounts from the accepted-order link without a new certainty column or user toggle. Keep the original due date and use the current forecast date.
- [ ] Through the mobile API and disposable PostgreSQL, accept an order, partly settle its receivable, and evaluate another order. Verify that actual cash appears once and the forecastable remainder moves by 0, 5, and 15 days in base, downside, and severe.
- [ ] Cover a revised expected date and confirm that an overdue receivable without one stays visible in Cash without contributing forecast cash.
- [ ] Preserve affected older snapshots and results as history. At the server action boundary, require fresh confirmation and evaluation before they can support acceptance or approval. Verify the refresh in the app and exercise the Cash workflow.
