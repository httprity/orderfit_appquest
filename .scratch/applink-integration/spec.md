# OrderFit Applink integration

**Status:** ready-for-agent

**Design agreed:** 2026-11-27

## Release scope

Deliver OrderFit Pro through Banglalink using Applink OTP, Subscription, and SMS. The first release target is Limited Production with whitelisted Banglalink numbers. Public launch requires a separate release decision. CaaS is a separately gated second release for one paid PDF export. USSD is deferred.

OrderFit Pro covers SMS alerts for reserve breaches, completed evaluations, and pending approvals. Order assessment, existing results, and order approvals are available independently of plan status. OrderFit sign-in and business membership control access to the app. Carrier OTP verifies the billing number for a specific carrier action. The deterministic engine owns financial results, and order approval and dispatch retain their existing password and sandbox boundaries.

## Commercial terms and release gates

| Offering | Billing terms | Price | Gate |
|---|---|---|---|
| OrderFit Pro | Recurring monthly Banglalink subscription | TBD BDT per month | Confirm the actual supported amount and tax treatment, if applicable, before enabling real subscription signup. |
| Decision report export | One charge for a PDF of one saved evaluation revision, purpose `decision_report_export` | TBD BDT per purchase | Confirm the supported amount and tax treatment, if applicable, and provision CaaS before enabling real charges. |

The backend resolves the price and purpose from approved configuration. The app shows the exact amount and frequency or one-off purpose before the user consents. If the disclosed terms change before submission, require disclosure and consent again. Persist the accepted terms and timestamp before any provider action. Synthetic amounts are allowed in the official mock environment. Unpriced and unprovisioned actions stay disabled in the app and fail closed in the API.

The user has Applink API access for later validation. The repository records SMS, Subscription, and OTP approval for the primary application. Verify service provisioning, configured callback URLs, static allow-listed egress, and test-number whitelisting at the release gate. CaaS provisioning for the target application requires separate confirmation. [Existing provisioning record](../../docs/appquest/APPLINK-INTEGRATION.md#environments--live-provisioning-status)

## Phase 1 — Subscribe, receive alerts, and cancel

### Signup and ownership

1. A signed-in business owner opens Plan, sees the recurring terms, chooses a Banglalink billing number, and consents. Only an owner can start signup, change the billing number, or request cancellation in the app. Business members can read the business's plan status and masked number.
2. The business can have one subscription at a time. Reserve the billing number for at most one business while activation, service, or cancellation is pending or active. Enforce the reservation durably across concurrent requests, including differently formatted forms of the same number. Preserve an opaque provider subscriber identifier as issued. Release the reservation only when the prior activation is conclusively closed without a subscription or the carrier confirms cancellation. An ambiguous result keeps the reservation in place.
3. Persist consent, the linked business and actor, the terms and their version, the attempt identifier, expiry, and replay identity. Request an OTP from Applink. The app receives an opaque attempt ID and expiry. The owner submits the code against that attempt. Use the existing contract's five-minute default expiry and five-attempt verification cap, with server-enforced request throttling and a resend cooldown.
4. Show pending activation until subscriber-specific provider evidence confirms the result. A confirmed `REGISTERED` or `TRIAL` state enables alerts, subject to opt-out. Initial, registration-pending, blocked, unregistered, and unresolved activation states confer no entitlement. A carrier-confirmed trial can be represented if it occurs. This release does not introduce a trial offer.
5. A number change requires confirmed cancellation of the old subscription, followed by new consent and OTP verification for the replacement. This introduces a possible gap in alert service and avoids overlapping charges or ambiguous SMS opt-outs.

### Alerts and SMS commands

| Trigger or command | Expected behavior |
|---|---|
| An order first enters a confirmed reserve breach | Send a reserve-breach alert once for that transition. |
| A new confirmed evaluation becomes ready | Send an evaluation-ready alert once for that result. If that evaluation also first reveals a breach, send only the breach alert. |
| An approval bundle first becomes reviewable | Send an approval-needed alert once for that bundle. |
| `STATUS` | Reply with a generic instruction to open OrderFit to review status. Return no business-specific status over SMS. |
| `STOP` or `UNSUB` | Immediately suppress alerts for the source number and request cancellation of its linked recurring plan. Duplicate commands converge on the same outcome. Only confirm cancellation by text when carrier evidence confirms it. |

Alerts identify the kind of event and tell the recipient to open OrderFit. Keep business and customer details, order references, amounts, and balances in the signed-in app. Signup starts in the app. SMS has no signup or order-action authority.

Create alert work from persisted business events, deduplicated by business and stable event identity. Recheck current plan entitlement and opt-out immediately before handing an alert to Applink. A message already handed to the carrier can still arrive after cancellation is requested. Record provider submission and delivery reports separately. An ambiguous submission must be reconciled or reviewed before any repeat send. App cancellation also suppresses alerts immediately, keeps cancellation pending until carrier confirmation, and clears entitlement when confirmed. An unsolicited or unmatched SMS must never change another business's subscription.

## Phase 2 — Buy and retrieve a decision report PDF

1. An authenticated business owner with a confirmed active Pro plan uses its verified billing number to purchase a PDF of a saved evaluation revision owned by that business. Before charging, bind the purchase to the business, revision, purpose, exact BDT amount, and accepted terms. Existing purchases reopen under their original identity.
2. Persist the unique carrier transaction ID before step one. An OTP sent response (`P1003`) means the attempt awaits OTP. Verification can move the charge to submitted. Only authoritative transaction-specific carrier evidence matching both transaction ID and expected amount can record `PAID`. Ambiguous timeouts become `UNKNOWN` and remain available for reconciliation or support. Start a fresh payment only after definitive evidence that the prior attempt did not charge.
3. Fulfill a confirmed charge by creating one PDF purchase entitlement for that evaluation revision. Retries after generation failure use the same purchase and charge, and the UI shows paid with the PDF pending until available. Authorized members of the purchasing business can download the PDF repeatedly. Each download rechecks current membership. A subsequent Pro lapse preserves the existing purchase. Purchasing a different evaluation revision requires a separate payment.

## Shared integration contract

- **Authority and data.** Only the backend calls Applink. Keep provider credentials, raw subscriber identifiers, OTPs, provider references, and correlators out of app responses and logs. Restrict phone data to the backend processes that need it. Scope all plan, attempt, charge, and download operations to the authorized business.
- **Consent and replay.** Use authenticated app-facing requests and UUID `Idempotency-Key` values for writes. Same actor, business, route, key, and request return the recorded result without repeating the provider action. A changed request under the same key returns conflict. A new key must still respect the existing pending attempt, plan, or purchase. Never retain a raw OTP in replay records.
- **Reopening and recovery.** After interruption, the mobile app recovers the authorized pending plan, attempt, or purchase and shows the persisted state. Provide an authenticated read or recovery mechanism wherever the existing contract lacks one. A new OTP request requires the prior attempt to be conclusively closed and any cooldown to have elapsed. A timeout after potential provider admission must never trigger an automatic second action.
- **Callbacks.** Authenticate the provider source and validate application identity and payload. Strip secrets before logging or persisting. Durably accept and deduplicate valid events before acknowledging them. Process them asynchronously with idempotent effects. Duplicate or delayed evidence must not restore an old entitlement or settle the wrong purchase. Ambiguous or conflicting evidence goes to reconciliation.
- **Reconciliation.** Read plan and charge state from PostgreSQL on sign-in and screen load. Reconcile stale subscriptions asynchronously with subscriber-specific carrier evidence such as `getSubscriberChargingInfo` when provisioned. Use `base_size` for read-only connectivity testing. For CaaS, require matching transaction-level evidence from a callback or an approved provider reconciliation or support path. Keep unresolved charges visible as unknown.
- **API alignment.** Start from the existing `/api/v1/applink` subscription and charge contracts and `/applink/callbacks` routes. Amend the documented role rules, cancel-pending and recovery semantics, SMS alert authority, purchase revision binding, and authorized download contract before changing their producers and consumers. Preserve safe error shapes and explicit unavailable states. [Existing app contract](../../docs/appquest/APPLINK-INTEGRATION.md#app-facing-endpoints-finalized-sd-02-contract-sd-01-prices-gated)

## Acceptance evidence

| Gate | Required evidence |
|---|---|
| Local mock and disposable PostgreSQL | Exercise activation, expired and exhausted OTP, resend cooldown, duplicate requests and callbacks, concurrent number claims, wrong-role and cross-business access, app restart and timeout recovery, late evidence, blocked or cancelled plans, alert deduplication, `STATUS`, both forms of opt-out, and cancellation before queued delivery. Verify no secrets in app responses or captured logs. |
| Phase 1 Limited Production | With the confirmed monthly price and a whitelisted Banglalink test number, record sanitized evidence of consent, real OTP, carrier-confirmed Pro activation displayed in the app, a displayed handset alert, and carrier-confirmed cancellation with alerts suppressed. Exercise app cancellation and SMS opt-out as separate runs. Verify the existing core OrderFit workflow is available before and after subscription. |
| Phase 2 local acceptance | Exercise duplicate submission, interrupted charge recovery, mismatched settlement evidence, out-of-order notifications, cross-business download denial, paid PDF generation retry, and repeat download after plan lapse. Verify one charge and one fulfillment for the same purchase. |
| Phase 2 Limited Production | With separately confirmed CaaS access and an approved export price, demonstrate one real BDT charge on a whitelisted number, matching carrier settlement, and a retrievable PDF after app restart. |

Use synthetic business data and keep test numbers, OTPs, secrets, and financial documents out of evidence. Link verification to `SD-01`, `SD-02`, `SD-04`, `BE-05` through `BE-07`, `FE-09`, `QA-04`, and `QA-05` as applicable. Publishing this spec records the design agreement. Price approval, carrier verification, implementation and public release each have their own acceptance criteria.
