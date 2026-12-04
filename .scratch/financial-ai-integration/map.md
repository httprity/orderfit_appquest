# Financial AI integration map

## Notes

See the [integration spec](spec.md) for the agreed contracts. This map tracks local implementation decisions and links to the evidence in each ticket.

## Decisions so far

- [01 Records coverage](issues/01-records-coverage.md) lets owners declare coverage and withholds decisions when coverage is insufficient.
- [02 Explicit terms and typed costs](issues/02-explicit-terms-and-costs.md) evaluates saved payment terms and dated costs while retaining legacy draft support.
- [03 Business policy](issues/03-business-policy.md) freezes advance and reserve limits in snapshots and uses Downside for the order headline.
- [04 Exact acceptance](issues/04-exact-acceptance.md) persists the evaluated Normal schedule in the cash ledger with revision and approval checks.
- [05 Fit preview](issues/05-fit-preview.md) compares proposed terms and the minimum advance before a user explicitly edits and saves an order.
- [06 Template Ask](issues/06-ask-template.md) explains saved order evidence through a read-only template.
- [07 Shared cash forecast](issues/07-shared-cash-forecast.md) uses the same cash projection for Home, Cash and order assessment.

## Fog

- [08 Coordinated rollout](issues/08-coordinated-rollout.md) remains open for integrated release evidence, including installed-app and hosted acceptance.
- [09 Live-provider Ask](issues/09-ask-live-provider.md) remains open for provider acceptance.
- Final review fixes are underway. Their verification is tracked separately.
