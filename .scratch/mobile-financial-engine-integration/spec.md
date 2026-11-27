# Mobile financial engine integration

Status: ready-for-agent

## Problem Statement

OrderFit currently treats an outstanding customer payment from an accepted order as certain on its forecast date. A business can see enough cash to cover payroll or supplier bills in the downside forecast even if that customer pays late.

The mobile app also lacks two ways to ask how cash would change. A user cannot run a natural-language what-if against the current confirmed order inputs through the mobile API. After an accepted order is cancelled, the business cannot record which amounts are no longer collectible, which costs survive, and which new cash movements are due. The engine already has what-if computation and cancellation logic, but the mobile workflow does not supply the required inputs or present the results.

## Solution

Treat the outstanding forecastable amount from an accepted order as an expected receivable. Keep actual settlements in cash history and apply the existing delay assumptions only to the outstanding forecastable amount. Require fresh review before acting on an affected older forecast.

Give the mobile app a preview-only AI what-if action. A user asks a question against current confirmed inputs and sees an engine-calculated comparison with accurate provenance. Changes to the order continue through the existing edit, confirmation, and evaluation workflow.

Let owners and risk officers record a full cancellation of the remaining customer commitment on an accepted order. The recorded cancellation changes both Cash and subsequent forecasts. Preserve actual settlement history, carry forward amounts still owed, and reconcile cancellation-related cash movements against their forecast amounts.

## User Stories

1. As an owner, I want an outstanding accepted-order payment to move in downside and severe forecasts, so that I can assess whether the business can pay its bills if a customer pays late.
2. As a risk officer, I want a partial settlement to stay on its actual date while the forecast stresses the remaining amount, so that money already received is available exactly once.
3. As a risk officer, I want a revised expected date to drive the forecast while the original due date remains visible, so that I can distinguish the original commitment from the current forecast.
4. As an owner, I want an overdue receivable without a revised expected date to stay visible without contributing forecast cash, so that a missed payment date does not create fictional liquidity.
5. As someone reviewing a past decision, I want the original forecast preserved, so that I can see the evidence available when that decision was made.
6. As an approver, I want the app to require fresh review before I use a forecast affected by the old rule, so that I decide using current cash assumptions.
7. As a mobile user, I want to ask how changing an order's payment terms would affect cash, so that I can compare options before deciding whether to edit the order.
8. As a mobile user, I want to see the interpretation, applied changes, and the resulting before-and-after assessment, so that I can tell whether OrderFit answered the question I asked.
9. As a mobile user, I want a clear clarification or unsupported response when my question cannot be evaluated, so that I can rephrase it without mistaking it for a financial verdict.
10. As an owner, I want the preview to leave the saved order and live evaluation unchanged, so that exploring terms cannot alter an existing decision.
11. As a mobile user, I want a clear refresh instruction when the inputs change during a request, so that I do not use a stale comparison.
12. As a mobile user, I want the available template fallback to be labelled accurately, so that I know how my question was interpreted.
13. As a mobile user, I want to know that my question may be sent to the configured provider in live mode, so that I can choose what to type.
14. As an owner or risk officer, I want to record a full cancellation against an accepted order with its effective date and evidence, so that Cash and future evaluations reflect what happened.
15. As a finance operator, I want the cancelled amount to stop appearing as collectible, so that I do not try to settle an extinguished receivable.
16. As a finance operator, I want an overdue unpaid amount to remain distinguishable from a settlement, so that a missed due date cannot create cash history or make an advance refundable.
17. As an owner, I want to identify which supplier costs remain payable and which were avoided, so that I can plan for the bills that survive cancellation.
18. As an owner, I want the cash effect of an agreed refund, supplier charge, compensation, or resale proceeds to appear on its supported forecast date, so that I can assess the resulting cash position.
19. As a finance operator, I want to record actual cancellation receipts and payments separately and link them to their forecast amounts, so that only the outstanding balance stays in the forecast.
20. As an owner, I want to retain the advance already received and see any agreed refund as a separate outgoing amount, so that I can explain both entries in the cash history.
21. As a finance operator, I want to review pending cheques when recording a cancellation, so that a later clearance can be reconciled without reinstating the cancelled debt.
22. As a finance operator, I want a later bank credit to appear once as actual cash without issuing a refund automatically, so that the ledger matches the bank and any refund remains a deliberate action.
23. As an owner, I want to record a cancellation after its effective date, so that administrative delay does not force me to invent a date or rewrite the opening balance.
24. As a risk officer, I want unresolved historical cash evidence to require review, so that an unsupported cancellation forecast cannot produce a new verdict.
25. As an owner or risk officer, I want to correct a cancellation with a reason while preserving prior evidence, so that I can resolve mistakes without erasing how an earlier decision was made.
26. As a mobile user, I want to retry an interrupted cancellation or settlement safely, so that reconnecting cannot duplicate the change or the cash movement.
27. As a risk officer, I want separate visibility into forecast cash impact, unrecovered spending, and any confirmed loss supported by evidence, so that I do not confuse those amounts with the order's original projected profit.

## Implementation Decisions

### Accepted-order receivable certainty

- Derive expected certainty from the accepted-order link for outstanding incoming amounts on new confirmed snapshots. Use the existing obligation, forecast date, and settlement evidence. A new certainty column or user-controlled certainty toggle is outside this release.
- Preserve recorded cash movements on their actual dates, using the existing opening balance reconciliation where applicable. Apply the existing base, downside, and severe assumptions to the forecastable remainder. Downside delays eligible collections by 5 days and severe by 15 days. Preserve the original due date and retain the current rule for overdue receivables without a revised expected date.
- Preserve previously stored snapshots and results. Identify forecasts affected by the former rule and require fresh confirmation and evaluation before any action that relies on them, including acceptance or approval. Enforce this at the action boundary.

### Mobile AI what-if preview

- Expose the order-scoped what-if operation through the mobile API. Authenticate and authorize business access. Load the current confirmed snapshot on the server and validate the requested snapshot ID, input version, financial revision, and applicable forecast freshness. A stale request returns the existing stale-evaluation conflict and asks the app to refresh.
- Run the existing agent and deterministic evaluator over the confirmed input and a hypothetical copy. Release the database transaction before provider work. Recheck the snapshot, versions, and applicable forecast freshness before returning a successful comparison.
- Return the typed agent result, including interpretation, applied changes, before-and-after assessment where available, and provenance. Surface clarification, unsupported requests, and failures explicitly. Use the existing order edit, confirmation, and evaluation flow to adopt terms.
- Send the question and interpretation instructions to the configured provider. Keep snapshots, cash history, customer records, and evaluation data local. Keep raw question text out of routine logs and tell users that live mode may send their question to the provider.
- Show the **AI live** badge only for live provenance. Make template fallback identifiable, and preserve accurate recorded and mock provenance where those modes are used.

### Recorded order cancellation

- Support actual full cancellation of the remaining customer commitment on an accepted order. An owner or risk officer records the effective date, actor, evidence, treatment of affected amounts, and agreed dated cash flows. Store the recording timestamp separately. Use the business calendar for financial dates.
- Preserve original obligations, settlement history, and prior cancellation revisions. One recorded cancellation governs the collectible amounts shown in Cash and the cancellation input to subsequent evaluations. Prevent ordinary settlement from allocating money to an extinguished balance. Preserve supplier payables that remain owed and exclude avoided costs from the forecast.
- Use actual settlement evidence to identify amounts received or paid. An overdue date alone cannot establish settlement, even where the engine's existing date-based cancellation treatment would have inferred it. Preserve historical cash and use reconciled pre-cutoff evidence for amounts represented in the opening balance. Surface unresolved evidence for review before issuing a new verdict.
- Model supported agreed refunds, supplier charges, compensation, and resale proceeds as dated cancellation flows. Link actual movements to their source flow, forecast only the remainder, and count each actual movement once. Validate refunds against cash supported by receipt evidence and prevent corrections that contradict recorded cash. Keep the engine as the authority for cancellation forecast calculations.
- Review pending cheques at cancellation. Preserve cheque history. A later credit is recorded once and flagged for reconciliation, with no allocation to the extinguished amount and no automatic refund. A subsequent return continues to reflect the actual bank debit.
- Store a correction as a new revision with a reason and validate it against existing settlement and cheque evidence. Use existing business-scoped authorization, idempotency, and transaction patterns. Serialize writes that can compete with settlements or cheque events, and invalidate affected reviews and action eligibility when relevant cash assumptions change.
- Present cancellation cash effects separately from original projected profit. Present unrecovered spending and confirmed loss as distinct results when supported by the recorded evidence.

## Testing Decisions

- Use the existing mobile HTTP entry points and disposable PostgreSQL integration suite as the primary backend acceptance seam. Exercise public requests, persisted state, and later evaluations through the restricted runtime role. Use the app for the actions and feedback users see. Reuse existing accepted-order, settlement, forecast freshness, cheque, and idempotent retry scenarios.
- For receivable certainty, accept an order, partly settle the receivable, and evaluate a second order. Check the persisted cash series for the actual settlement and only the forecastable remainder on the base, downside, and severe dates. Cover a revised expected date, an unscheduled overdue remainder, and a pre-rollout affected forecast that remains readable but cannot be used for a new action.
- For what-if, exercise the mobile route with a fake provider and current, missing, unauthorized, cross-tenant, and stale inputs. Change the financial revision during a controlled request and verify that the stale comparison is rejected. Check that the stored order, confirmed snapshot, and live evaluation remain unchanged. Verify that the provider request contains only permitted interpretation data and that the app distinguishes live provenance, fallback, and non-result states. The separate BE-09 acceptance check requires a genuine in-app **AI live** result with a configured provider.
- For cancellation, record and correct a full cancellation through the app and API. Verify the Cash view and a later persisted forecast against the same evidence. Cover an overdue unpaid customer balance, a retained supplier payable, an avoided cost, an advance that constrains a refund, and a partial actual refund whose remainder alone stays in the forecast. Exercise recording after the opening balance cutoff, unresolved evidence, a cheque that clears after cancellation, stale and unauthorized writes, retries, and competing settlements or cheque transitions. Check the amounts, dates, allowed actions, and audit history visible through public boundaries.
- Reuse existing engine fixtures for schedule and financial semantics. Add a focused engine check where the agreed overdue-settlement behavior changes the existing date-based treatment. Fixture results alone do not establish app or PostgreSQL integration.

## Out of Scope

- Partial cancellation of the customer commitment and hypothetical cancellation simulation.
- Applying what-if changes directly, accepting an order from a preview, or persisting editable what-if scenarios.
- Automatic refunds, bank or payment-provider execution, and outbound customer or supplier communication.
- A general-purpose certainty editor or a new write-off workflow.
- Rewriting historical decisions or extending these mobile changes to the legacy web backend.

## Further Notes

Implement the receivable certainty fix first. Verify the AI preview independently. Review recorded cancellation as its own app-to-database workflow.

EN-06 supplies the existing engine capability. The cancellation release requires additional mobile integration evidence. BE-09 completion still requires a genuine in-app live result. Record actual acceptance evidence in the AppQuest task tracker as implementation proceeds.
