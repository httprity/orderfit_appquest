# 08: Record and read a confirmed receipt

Status: ready-for-agent
Category: enhancement
AppQuest: BE-10, receipt slice
Blocked by: 03 for the common cash-event and review freshness rules

Let an authorized finance operator record a dated confirmed receipt against the correct receivable and read it in Cash. Agree the minimal event and screen contract with Samprity and Tayeb. This slice supplies the receipt primitive for cheques.

## Acceptance criteria

- [ ] A permitted operator records the business-scoped receivable, actual effective date and positive BDT amount. The phone reads the persisted receipt and its confirmation state.
- [ ] The receipt, canonical cash event and audit evidence commit together. Cash projections count the confirmed amount once and affected reviews become stale. Preserve the existing expected-versus-confirmed distinction.
- [ ] A concurrent or lost-response retry returns the original receipt. Cross-business, unauthorized and invalid requests leave no partial state. Check the result through the API on disposable PostgreSQL and demonstrate the Cash view in Expo.
- [ ] Agree the receipt linkage and correction rules with the engine and mobile leads before exposing cheque transitions. BE-10 closes after 09 meets the cheque and engine acceptance gate.
