# 05: Forecast and settle cancellation cash flows

**What to build:** Let a finance operator see agreed cancellation amounts in the forecast and link actual cash to each amount as it is received or paid. See the [integration spec](../spec.md).

**Blocked by:** [04: Record a full cancellation and update Cash](04-record-full-cancellation.md).

**Status:** ready-for-agent

Category: enhancement

- [ ] Record supported dated refunds, supplier charges, compensation, and resale proceeds as cancellation flows. An agreed flow affects the forecast. Actual cash requires separate evidence and is linked to the flow.
- [ ] Base refund eligibility on recorded receipt evidence. An unsupported refund amount produces a reviewable conflict rather than a financial verdict or an actual posting.
- [ ] Record an actual partial refund through the app and mobile API. Verify in disposable PostgreSQL that the cash movement appears once on its actual date and only the remainder stays in the next forecast. Verify retry and allocation checks.
- [ ] Keep the original projected profit distinct from cancellation cash effects, unrecovered spending, and any confirmed loss supported by the evidence.
