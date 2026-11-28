# Applink integration map

## Notes

- [Agreed spec](spec.md)
- [AppQuest tracker](../../docs/appquest/tasks.json) records assignment progress and release evidence.

| Ticket | Local blockers | AppQuest cross-reference |
|---|---|---|
| [01 Verify Applink connectivity](issues/01-verify-applink-connectivity.md) | None | SD-04, OPS-02, QA-04 |
| [02 Activate OrderFit Pro from the app](issues/02-activate-orderfit-pro.md) | None | SD-02, BE-05, FE-09, QA-05 |
| [03 Cancel Pro and replace the billing number](issues/03-cancel-pro-and-replace-billing-number.md) | 02 | BE-05, BE-07, FE-09, QA-05 |
| [04 Deliver SMS alerts and handle STATUS](issues/04-deliver-sms-alerts-and-status.md) | 02, 03 | BE-07, QA-05 |
| [05 Verify Pro in Limited Production](issues/05-verify-pro-in-limited-production.md) | 01, 02, 03, 04 | SD-01, SD-04, BE-05, BE-07, FE-09, QA-04, QA-05 |
| [06 Purchase and recover a decision report PDF](issues/06-purchase-and-recover-decision-report.md) | 02, 03 | SD-02, BE-06, FE-09, QA-05 |
| [07 Verify one CaaS purchase in Limited Production](issues/07-verify-caas-in-limited-production.md) | 05, 06 | SD-01, SD-04, BE-06, FE-09, QA-04, QA-05 |

## Decisions so far

- Tickets 01 and 02 are the initial work. Ticket 02 can proceed with mock amounts and provider responses while live access is configured for 01.
- [Ticket 02](issues/02-activate-orderfit-pro.md) passed the local activation journey with the validating mock and disposable PostgreSQL. Limited Production verification remains open.
- [Ticket 03](issues/03-cancel-pro-and-replace-billing-number.md) passed local cancellation and replacement checks with the mock and disposable PostgreSQL. Tickets 04 and 06 can proceed in parallel. USSD remains deferred.
- [Ticket 04](issues/04-deliver-sms-alerts-and-status.md) passed local SMS dispatch, STATUS,
  cancellation suppression, and delivery-report checks with the mock and disposable PostgreSQL.
- [Ticket 06](issues/06-purchase-and-recover-decision-report.md) passed Expo web purchase,
  lost-response recovery, and download with the validating mock and disposable PostgreSQL.
- Limited Production evidence includes provider-originated callbacks correlated to stored state and confirmation that test subscriptions are cancelled after testing.

## Fog

- Confirm the monthly price and applicable tax treatment before 05.
- Confirm CaaS provisioning, export price, and applicable tax treatment before 07.
- Confirm the target environment, whitelisted numbers, callback routes, and approved test operator before paid testing.
