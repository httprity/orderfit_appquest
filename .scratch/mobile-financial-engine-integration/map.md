# Mobile financial engine integration

The [implementation spec](spec.md) captures the agreed scope and acceptance criteria.

## Decisions so far

- Stress the outstanding portion of an accepted order's expected receivable from its current forecast date. Keep settlements on their actual dates and retain the original due date. Use the existing downside and severe delay assumptions.
- The first cancellation release records actual cancellations and reflects their cash effects in subsequent evaluations. Hypothetical cancellation is deferred.
- The first AI what-if route returns a preview based on current confirmed inputs. Adopting changed terms uses the existing order edit, confirmation, and evaluation workflow.
- Preserve pre-rollout forecasts as historical evidence. Require fresh confirmation and evaluation before acting on a forecast affected by the former certainty rule.
- The first cancellation release covers full cancellation of the remaining customer commitment. Partial cancellation is deferred.
- Use actual settlement evidence when determining cash already received or paid. A passed due date is insufficient. A supplier bill that remains owed stays payable.
- Owners and risk officers may record a cancellation and its agreed financial terms with actor and evidence recorded. Actual refunds require separate cash evidence.
- Template fallback can pass integration checks with accurate provenance. BE-09 remains open until an in-app request genuinely shows AI live.
- Derive expected certainty from the accepted-order link on fresh snapshots. Cover an accepted and partly settled order in a regression test that checks a later order's persisted downside and severe forecasts.
- Use the recorded cancellation in both Cash and forecast. Preserve receipts already recorded, show the cancelled amount as no longer collectible, and carry payable balances that survive the cancellation.
- Link actual cancellation receipts and payments to their scheduled cancellation flows. Forecast only the outstanding balance and count the actual cash movement once.
- Record corrections as new revisions with a reason and keep previous evidence. Reject conflicts with cash already recorded and require fresh confirmation for affected evaluations.
- Recheck what-if freshness after the interpretation and computation. Release database transactions before contacting the provider.
- Send only the question and interpretation instructions to the provider. Keep snapshots and cash history local, omit raw questions from routine logs, and tell app users that their question may be sent to the provider in live mode.
- Review pending cheques when recording a cancellation. Preserve cheque history and record any later bank credit once as actual cash for reconciliation. The credit does not reopen the cancelled receivable or automatically issue a refund.
- Allow late recording of a cancellation with its original effective date and a separate recording timestamp. Use reconciled settlement evidence for cash already received or paid. Carry forward surviving balances and surface unresolved cash evidence for review before issuing a new verdict.

## Implementation sequence and acceptance

1. Fix accepted-order receivable certainty first. Verify through the mobile API and disposable PostgreSQL that a later persisted evaluation delays only the unsettled amount. Verify refreshed review for affected historical forecasts and exercise the Cash workflow.
2. Verify the AI preview independently. Exercise preview, stale-input rejection, and accurate fallback provenance through the app. Close BE-09 only after an in-app request displays genuine AI live provenance.
3. Review recorded cancellation as its own app-to-database workflow. Verify through the mobile API, disposable PostgreSQL, and Cash that cancelled balances stop being collectible, surviving payables remain due, and actual cash is counted once. Cover late recording, overdue unpaid receivables, partial refund settlement, correction history, and cheque clearance after cancellation.

## Fog

No open product decisions from this interview.

## Ticket Status

- [01: Stress-test unpaid accepted-order receivables](issues/01-stress-test-accepted-order-receivables.md) — **resolved** (`c59ae79`, merged in `07a38ad`).
- [02: Run a what-if preview from the mobile app](issues/02-mobile-what-if-preview.md) — **resolved** (`96fdb44`, merged in `aee007d`).
- [04: Record a full cancellation and update Cash](issues/04-record-full-cancellation.md) — **resolved** (`94219bd`, merged in `2cbc5c3`).
- [05: Forecast and settle cancellation cash flows](issues/05-settle-cancellation-cash-flows.md) — **resolved** (`2c5afe9`, merged in `de03e84`).
- [07: Reconcile cheques that clear after cancellation](issues/07-reconcile-cheques-after-cancellation.md) — **resolved** (`a285cb4`, merged in `bc34144`).
- [06: Record late cancellations and preserve corrections](issues/06-record-late-cancellations-and-corrections.md) — integrated and PostgreSQL-verified. Mobile screen acceptance remains open.
- [03: Verify genuine AI live in the app](issues/03-verify-ai-live-in-app.md) — pending provider configuration and in-app acceptance. BE-09 stays open.
