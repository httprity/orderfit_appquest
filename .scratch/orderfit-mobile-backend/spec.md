# OrderFit mobile backend and first live order journey

Status: ready-for-agent

## Agreed pre-deployment scope

The first live order journey below is an implementation milestone within a broader pre-deployment phase. This phase covers mobile cash setup and cash events, order entry and correction, review and evaluation, comparison of counter-terms, acceptance of safe original terms, sandbox proposal approval and dispatch, and receipt and cheque tracking. Document extraction, interactive what-if, buyer reply intake and reassessment, and the remaining administrative screens are follow-on work.

Before public deployment, verify the agreed workflow from Android and iOS against the local standalone mobile API and PostgreSQL using synthetic data. Verify that retries recover the original saved order, acceptance, or sandbox dispatch receipt. In the release build, each visible feature must work against the standalone API or explicitly indicate that it is unavailable. Keep mock mode for development.

The phase also requires a deployment runbook and an agreed app-facing Applink interface. Public deployment and Applink provider calls follow local acceptance.

### Agreed order and cash rules

- Correct an order before acceptance through a new revision, confirmation and evaluation. Preserve historical evaluations and prevent stale approvals from executing. Acceptance requires a current, safe evaluation of the original terms. Counter-term comparison and proposal end at sandbox dispatch for this phase. Acceptance of negotiated terms is follow-on work.
- Record partial or full settlement against a specific receivable or payable using its actual amount and date. Keep the remainder outstanding. An exact retry recovers the same settlement. An effective cash change invalidates evaluations using the previous financial revision.
- Recheck the outstanding amount when saving a settlement. Allocations above that amount are rejected. An operator can record an actual excess as a separate unallocated cash entry.
- A received or deposited cheque remains pending. Clearance records actual cash once. Dishonour before clearance removes the forecast cheque inflow and leaves the unpaid amount outstanding. For a credit subsequently returned, record the actual dated debit. Record fees or scheduled recoveries only with explicit evidence.
- A replacement payment and a pending cheque share the same outstanding receivable. If both clear, preserve both cash movements, allocate only up to the unpaid amount, and flag the excess for reconciliation.
- Preserve the original due date. Overdue receivables remain visible and enter the forecast again only with an explicit revised expected date. Overdue payables remain funding obligations.
- Forecast overdue payables as immediately due unless the business records an agreed later payment date. Show this assumption in review and keep the original due date.
- A replacement opening balance has an explicit start-of-day cutoff. Reconcile earlier postings against it before using it for evaluation. Preserve those postings as history, count included cash once, and carry outstanding obligations forward.
- Owners and risk officers manage cash entries, settlements, cheque transitions, and corrections. Keep original postings and record a linked correction with a reason. Record actual bank reversals as dated cash movements. Existing read and order-preparation permissions still apply.
- Keep request-driven evaluation with persisted operation state while it meets runtime and interruption-recovery acceptance. Add a worker if the agreed workload or recovery behavior requires it.

### Implementation sequence

| Slice | Release evidence |
|---|---|
| Confirm the existing order journey (01–04, BE-01, EN-08, FE-05) | An authenticated app session creates and reopens one saved order after an ambiguous response. Confirmed inputs yield the same persisted evaluation after reconnecting. |
| Complete order correction and acceptance (FE-05) | A correction requires review and confirmation again. Old evaluation and approval evidence remains available as history. Current safe original terms can be accepted once, with scheduled flows visible in the next evaluation. |
| Complete sandbox dispatch on mobile (05–06, BE-02, FE-08) | A current exact bundle can be approved and dispatched after password re-entry. The app recovers the same simulated dispatch receipt after reopening. |
| Complete Cash, settlement and cheques (08–09, FE-06, BE-10, FE-11) | A disposable PostgreSQL journey covers reconciliation at the opening balance cutoff, overdue items, partial settlement, cheque clearance and dishonour, corrections, duplicate requests and authority checks. Updated balances feed the existing compute boundary. |
| Verify the standalone release (QA-03, preparation for SD-02 and OPS-04) | Android and iOS exercise the scoped standalone workflow with synthetic data. Visible unsupported screens disclose their availability. The deployment runbook and app-facing Applink contract are ready for their own acceptance phases. FE-12 still requires the deployed endpoint. |

## Problem Statement

A small-business owner can walk through the Expo mockup, but needs the app to save a real order draft, show what assumptions went into its financial verdict, and record an approved sandbox action. The legacy web app has useful financial and security contracts. Its screens, session transport and API shapes differ from what the phone needs. The team needs one standalone mobile contract that tells Tayeb which flows are supported, Samprity which inputs and results to exchange, and Sazid what to verify and describe in the AppQuest submission.

## Solution

In the first live journey, a provisioned owner signs in on the phone, saves a complete Order draft, reviews and confirms the dated financial inputs, and sees a persisted verdict from the engine. When an eligible option exists, the owner previews one exact customer email, re-enters their password, approves the bundle and sees a durable Sandbox dispatch receipt. Live here means the phone uses the standalone mobile FastAPI service and PostgreSQL database. The customer email is simulated. Applink OTP and subscription are a separate integration journey.

Pantha also delivers the mobile endpoint inventory and generated TypeScript bindings, the P5 architecture and P6 Applink proposal pages, and a later receipts and cheque slice after the financial event contract is agreed.

## User Stories

1. As a provisioned user, I want to sign in with my OrderFit email and password, so that I can reach my business from my phone.
2. As a returning user, I want the app to restore a valid session, so that I can resume work after reopening it.
3. As a signed-out user, I want my prior session revoked on the server, so that it cannot continue to authorize business writes.
4. As a user whose session has expired, I want the app to request sign-in again, so that I can recover from an interrupted workflow.
5. As a business owner, I want access to follow current membership, so that removing a staff member takes effect on their next business request.
6. As a viewer, I want to inspect records I can read, so that I can follow an order without permission to change it.
7. As an order preparer, I want to select a customer from my own business, so that I can associate the order with the right account.
8. As an order preparer, I want to capture order date, delivery date, payment terms, value and any dated supplier cost in one save, so that a failed request leaves no partial draft.
9. As a user with an unstable connection, I want to recover the same saved order after a retry, so that one tap creates one draft.
10. As a business owner, I want to see the dated opening balance, existing obligations and Cash reserve used for review, so that I can check the financial basis before confirming it.
11. As a reviewer, I want missing or conflicting inputs identified, so that I can resolve them before trusting a verdict.
12. As a reviewer, I want a fresh review when order terms, obligations or reserve change, so that I confirm the inputs that actually apply.
13. As a business owner, I want a verdict, cash timeline and reserve shortfall from the engine, so that I can understand when and why cash becomes tight.
14. As a business owner, I want to compare the order as offered with feasible counter-terms, so that I can choose what to propose.
15. As a mobile user, I want evaluation progress and technical failures displayed distinctly from financial outcomes, so that I can tell when to retry or revisit the inputs.
16. As an approver, I want to see the exact email channel, recipient, subject and body, so that I know what I am authorizing.
17. As an approver, I want to re-enter my password for that specific approval, so that someone using my open phone cannot approve an action on my behalf.
18. As an approver, I want edits or expiry to invalidate the approval path, so that a superseded proposal cannot execute.
19. As an approver, I want the sandbox receipt to survive retries and app restarts, so that a timeout does not cause a second dispatch.
20. As an auditor, I want to trace the confirmed inputs, evaluation, approver and dispatch outcome, so that I can reconstruct what happened.
21. As a finance operator, I want to record a receipt against the right business and receivable, so that the same cash is counted once.
22. As a finance operator, I want to see whether a cheque was received, deposited, cleared or dishonoured, so that I can distinguish expected cash from confirmed cash.
23. As a business owner, I want a dishonour reflected in the linked dated cash event, so that future analyses use the resulting cash position and any recorded charge.
24. As a mobile frontend lead, I want generated types and an inventory identifying missing endpoints, so that live screens can migrate against the standalone contract.
25. As an engine lead, I want versioned financial inputs and outputs through one compute interface, so that API changes preserve the engine's financial meaning.
26. As an integration lead, I want the proposal to explain consent, callbacks and reconciliation for each Applink flow, so that we can distinguish planned behavior from verified behavior.
27. As an AppQuest reviewer, I want reproducible evidence of the phone-to-database journey and its sandbox boundary, so that I can see which submission claims were demonstrated.

## Implementation Decisions

- **Mobile owns the product contract.** Follow the Expo tasks and terminology, using Order in the product domain. The mobile service owns its schema, migrations and OpenAPI. Use legacy reference cases, transaction patterns and accepted financial/security contracts as inputs to the design. Choose mobile-specific routes and read models, and keep mock mode available. The mobile runtime has no dependency on the legacy service or database.
- **BE-01 establishes identity and the first write.** `POST /api/v1/auth/mobile/signin` returns `{token, session}`. Use opaque random Bearer tokens stored as digests, Argon2id passwords, an eight-hour absolute lifetime and a 30-minute idle lifetime. Provision synthetic users with one current business membership each. Restore through the authenticated identity read and revoke server-side on sign-out. Store the token in SecureStore, clear session and business-scoped caches on sign-out or session loss, and surface revocation failure without claiming success. Use generic credential failures, bounded sign-in attempts and redacted logs.
- **Tenant authority lives on the server.** Resolve identity from the session and verify current membership and role for each business request. Scope queries and enforce PostgreSQL row-level security using transaction-local actor and business context. API and worker use restricted runtime roles. Keep migrations and provisioning privileged separately. Expired or invalid sessions return 401, absent membership or insufficient permission returns 403, and an unknown resource in an authorized scope returns 404. Keep the error envelope stable and free of private details.
- **Save an Order draft atomically.** Persist the customer, reference, order and delivery calendar dates, payment days anchored explicitly to the order date for the first form, positive BDT amount in decimal-string minor units, and any optional amount/date supplier cost pair. Show the payment anchor in the phone form before confirming. Validate references, date ordering, ranges and business ownership at the API. Reject client-provided opening cash or reserve. An exact retry by the same actor and business returns the original result. The same key with different input returns a conflict. Show success only after persistence.
- **Review then confirm.** Resolve the dated opening cash, obligations and reserve policy revision from the business. Use synthetic backend data to supply those records for the milestone. Show the dated sources, review findings and assumptions. Confirmation atomically rechecks freshness and records an immutable input snapshot and actor evidence. Material changes require review again. Missing or unsupported required data blocks confirmation or analysis with a typed finding. Preserve prior results and approvals as historical evidence when superseded.
- **BE-11 and EN-08 define the handoff.** Inventory every call the phone makes, including legacy bindings still used and capabilities with no endpoint. Classify standalone routes by availability and regenerate TypeScript declarations from standalone OpenAPI. Agree lifecycle states, IDs, units, nulls, validation and error examples with Tayeb. Agree the verdict, risk level, dated cash timeline, reserve breach and shortfall, and counter-terms with Samprity and Tayeb before wiring financial result screens. A generated declaration alone does not establish runtime availability.
- **The engine owns every financial result.** Route evaluation through the single compute boundary. Persist the engine version, snapshot identity, verdict, cash series and options. Apply the engine's existing integer minor-unit arithmetic and bounded daily analysis. Compare the order as offered and the feasible alternatives against the dated Cash reserve. Track review findings, business workflow state, operation status and numeric verdict separately. Recover a timed-out evaluation through its original operation. AI may propose facts or wording for review in later slices.
- **BE-02 binds approval to exact content.** Offer one deterministic email draft from a current feasible option and a synthetic recipient. Both the negotiation and approval screens must display email. Bind the business, order and financial revisions, evaluation and option, complete recipient and message, purpose, expiry and sandbox mode into the bundle. Use an authorized owner for the demo and enforce the current approval role policy on the server. The existing exact-bundle contract supplies a five-minute, single-use password grant bound to user, Bearer session, business, purpose and bundle. Under that contract, bundle expiry is at most 24 hours and may be earlier when source validity ends. Consume the grant and record approval in one transaction. A replay of the original approval request recovers the existing approval without consuming another grant.
- **Dispatch records one simulated effect.** Recheck bundle, authority and input freshness before execution. Persist one run per admitted bundle and record the simulated effect, receipt and audit evidence together. Expose distinct pending and recorded states. After an ambiguous response, look up the original run or retry with the original request identity. A stale or altered bundle requires a new preview and approval. No mail or telecom adapter participates in this dispatch.
- **BE-10 is a later slice gated by EN-07.** Define receipt and cheque transitions with Tayeb and agree the linked cash-event contract with Samprity. Persist the cheque's identity, tenant, linked receivable or receipt, amount, date and status history. Received and deposited represent a pending receipt. Clearing records confirmed cash once at its actual effective date. Dishonour removes or delays the named expected receipt under the agreed engine contract and includes a recorded charge when applicable. Define reversals or corrections for previously posted receipts before exposing any corresponding transition. Require idempotent, transactional status and cash-event updates, validation for invalid transitions and immutable audit history. An effective cash change invalidates affected reviews.
- **SD-03 produces two proposal pages.** P5 diagrams Expo → FastAPI → dedicated PostgreSQL and the worker, compute and Applink boundaries. P6 describes consented OTP linking and subscription activation, plus the operational contract for OTP, SMS, USSD and CaaS. For each include purpose, allowed action, observable result, verification, and retry or reconciliation. Sazid's SD-02 is the source for agreed app-facing provider behavior. Keep provider credentials, callback handling and reconciliation on the server. Confirm entitlement and charge settlement from provider evidence. Draft in parallel and align the final flow with SD-02.

## Testing Decisions

- **Primary boundary** is the public mobile HTTP API with the normal restricted service role and a verified disposable PostgreSQL database. Use two businesses with distinct users, roles and records. Assert responses, durable state observable through reads, and required audit evidence. Exercise migration from the standalone scaffold and production-style session and tenant scope, including pooled reuse without context leakage. The checkout's mobile PostgreSQL cases and legacy session/authority and exact-bundle suites provide prior art.
- **BE-01 cases** cover successful sign-in and restore, invalid credentials, admission limits, absolute and idle expiry, logout, current membership and role changes, forged or cross-business IDs, invalid amounts or dates, concurrent exact retries and same-key conflicts. Verify a failed save leaves no partial draft and never creates another business's records.
- **Review and verdict cases** cover an accepted reference case with exact financial output, a missing-input case, a date or reserve change between review and confirmation, an input change during evaluation, repeat confirmation, and recovery after a lost evaluation response. Verify that a technical failure cannot become a persisted financial rejection and that a restarted client can read the saved verdict. Existing engine fixtures and compute adapter tests remain the numerical regression boundary.
- **BE-02 cases** cover the allowed owner path, denied roles, wrong password, expired and mismatched grants, session revocation, edited or stale content, and concurrent approval or dispatch retries. Read back one approval and one simulated receipt with the original message after a timeout. Verify that no customer/provider call is made by dispatch.
- **BE-11 gate** compares the entire frontend call inventory against standalone OpenAPI or an explicit missing entry, reproduces generation, and typechecks the consumer. Verify that moved screens use the standalone contract and report unavailable capabilities accurately.
- **BE-10 gate** exercises the accepted transition matrix, invalid or concurrent transitions, one-time confirmation of cleared cash, and the named-receipt dishonour case with the EN-07 reference result. Verify that a retry cannot duplicate a receipt, charge or adjustment.
- **Device acceptance** runs the first journey through the Expo app against the standalone environment, then reopens the app to verify session restoration, persisted order and receipt, and sign-out. Use a synthetic owner and show consistent email channel in preview and approval. This is the evidence for the app-level BE-02 gate. Record environment, exact checks and relevant screenshots or recording.
- **Proposal and provider acceptance** reviews P5/P6 against the agreed SD-02 contract. Local mock, deployed API, physical-device, and Limited Production provider checks each have their own evidence. Use authorized provider verification and Sazid's evidence for the AppQuest integration claim.

## Out of Scope

- A rebuild of the legacy web API or importing production web data into the mobile database.
- Self-service registration, multi-business selection, advanced Order Fitting, advance policy, saved plans, reply intake, full negotiation loops and AI-generated email in the first live milestone.
- Live customer messaging, bank transfers, lender commitments, and automatic cash movements. BE-10 records receipts and cheque events.
- Implementation or live proof of Applink provider operations as part of Pantha's first journey. Those are Sazid's tasks. SD-03 documents the interfaces and operational flows.

## Further Notes

| Checkpoint | Exit evidence | Coordination |
|---|---|---|
| BE-01 | Sign-in returns token and session. A Bearer-authenticated write persists for the right business and fails for invalid, expired or unauthorized sessions. | Tayeb integrates session lifecycle and the order form. |
| BE-11 | Every frontend endpoint exists or is named as missing. Types regenerated and copied to the mobile consumer. | Pantha and Tayeb review the inventory and generated contract. EN-08 governs the evaluation portion. |
| Confirmed order and verdict | Real mobile flow persists a reviewed snapshot and displays its engine result. | Samprity and Tayeb agree on EN-08 and the compute and display interfaces. |
| BE-02 | App approves the exact bundle after password step-up. First-milestone acceptance also demonstrates recovery of the simulated dispatch. | Pantha implements server authority, Tayeb wires the screens, Sazid verifies the device flow. |
| SD-03 | P5 diagram and P6 draft contain the required operational-contract table and reflect SD-02. | Draft alongside the backend work and review with Sazid. |
| BE-10 | Routes, migration and tests cover receipts, status changes and the dated engine cash event for dishonour. | Integrate after EN-07 and review the transition and read models with Tayeb. |

BE-12 through BE-14 are recorded as prior-work evidence. BE-15 records the standalone scaffold. The working tree includes a partial session and order-draft checkpoint and draft proposal material. Review that work when implementation is authorized. Closing any assignment still requires its own evidence in the AppQuest tracker. Publishing this spec is a planning checkpoint.
