# Standalone mobile API

The standalone FastAPI service (`backend/orderfit_mobile/`) owns the mobile
OpenAPI schema. The tables below cover every mounted standalone route, every
current client call in `mobile/src/lib/api/`, and the migration status of each
mobile screen. [System design](SYSTEM-DESIGN.md) describes the overall scope.

## Mounted standalone routes

### Infrastructure probes

| Method and path | Response | Notes |
|---|---|---|
| `GET /health` | `200 Liveness` (`{"status": "ok"}`) | Process liveness; no auth or DB required. |
| `GET /ready` | `200 Readiness` (`{"status": "ready"}`) or `503` (`{"status": "unavailable"}`) | Executes `SELECT 1` against the mobile DB. |

### Shared `/api/v1` routes

| Method and path under `/api/v1` | Request | Response | Permissions | Write retry behavior |
|---|---|---|---|---|
| `POST /auth/mobile/signup` | `SignUp` (`email`, `password`, `business_name`, optional `cash_settings`, retained optional compatibility fields `full_name` and `timezone` not persisted; `extra="forbid"`) | `201 SessionView` (`user_id`, `email`, `memberships`) | Public (persisted signup admission rate-limited before Argon2id hashing) | Not idempotent; duplicate email returns generic `409`; invalid `business_name` returns `422`; rate-limit exceeded returns `429`. |
| `POST /auth/mobile/signin` | `SignIn` (`email`, `password`; `extra="forbid"`) | `200 MobileSession` (`token`, `session: SessionView`) | Public (rate-limited) | Not idempotent; each valid call creates a new session. |
| `POST /auth/web/signin` | `SignIn` | `200 WebSession` (`session`, `csrf_token`) plus an HttpOnly session cookie | Public, exact allow-listed `Origin`, rate-limited | Not idempotent; returns no bearer secret. |
| `GET /auth/web/session` | — | `200 WebSession` (`session`, `csrf_token`) | Valid browser cookie and trusted Origin | Safe read; used to restore the browser session after reload. |
| `POST /auth/web/signout` | — | `204` (empty body) | Valid browser cookie, trusted Origin and matching `X-CSRF-Token` | Revokes the session and clears the cookie. |
| `GET /auth/me` | — | `200 SessionView` (`user_id`, `email`, `memberships`) | Valid Bearer session or validated browser cookie | Safe read. |
| `POST /auth/signout` | — | `204` (empty body) | Bearer token | Idempotent revocation; repeated calls with the same token return `204`. |
| `POST /auth/step-up` | `StepUpRequest` (`business_id`, `bundle_id`, `bundle_hash`, `purpose`, `password`; `extra="forbid"`) | `201 StepUpView` (`grant_id`, `expires_at`) | Valid Bearer session or browser cookie + password; cookie writes require origin and CSRF checks | Not idempotent; issues a short-lived single-use grant bound to user, session, business, purpose, and bundle. |
| `GET /businesses/{business_id}/cheques` | — | `200 ChequeView[]` | Current business member | Cheque status, immutable history and linked cash posting IDs. |
| `POST /businesses/{business_id}/obligations/{obligation_id}/cheques` | `RecordCheque`, UUID idempotency key | `201 ChequeView` | Owner or risk officer | Record a cheque received against an incoming obligation. |
| `POST /businesses/{business_id}/cheques/{cheque_id}/transitions` | `TransitionCheque`, UUID idempotency key | `201 ChequeView` | Owner or risk officer | Record deposit, clearance or dishonour. |
| `POST /businesses/{business_id}/cheques/{cheque_id}/replacement-payments` | `RecordSettlement`, UUID idempotency key | `201 ReplacementPaymentView` | Owner or risk officer | Preserve the actual credit and flag any amount above outstanding principal. |
| `GET /businesses/{business_id}/cash-forecast` | Optional `days` (1-366, default 30) | `200 CashForecastView` | Current member of `business_id` | Calculated series or blocked cash record state. Concurrent ledger changes can return `409 CASH_FORECAST_CHANGED`. |
| `GET /businesses/{business_id}/cash-settings` | — | `200 CashSettingsView` (`opening_cash`, `reserve_policy`, `records_coverage`, `max_advance_bps`, `reserve_buffer_minor`, `financial_revision`) | Current member of `business_id` | Safe read. |
| `PATCH /businesses/{business_id}/cash-settings` | `CashSettingsUpdate` with optional `opening_reconciliation` posting decisions | `200 CashSettingsView` | `owner` or `risk_officer`; coverage requires `owner` | Financial revision and any submitted pre-cutoff posting set must match. |
| `GET /businesses/{business_id}/cash-settings/opening-reconciliation` | `cutoff` calendar date | `200 OpeningCashReconciliationView` | Current member of `business_id` | Lists actual postings before the start-of-day cutoff and any saved dispositions. |
| `GET /businesses/{business_id}/obligations/{obligation_id}/date-revisions` | — | `200 ObligationDateRevisionView[]` | Current member of `business_id` | Returns immutable expected-date evidence in revision order. |
| `POST /businesses/{business_id}/obligations/{obligation_id}/date-revisions` | `RecordObligationDateRevision`, UUID idempotency key | `201 ObligationDateRevisionView` | Owner or risk officer | Exact retry recovers the same revision. A stale revision returns `409`. |
| `GET /businesses/{business_id}/customers` | — | `200 list[CustomerView]` (`id`, `name`) | Current member of `business_id` | Safe read. |
| `GET /businesses/{business_id}/customers/search` | Optional `q` and UUID `cursor` | `200 CustomerPage` (`items`, `next_cursor`) | Current member of `business_id` | Up to 25 buyers, sorted by `name`, then `id`. |
| `GET /businesses/{business_id}/obligations/search` | Optional UUID `cursor` and `order_id` | `200 ObligationSummaryPage` (`items`, `next_cursor`) | Current member of `business_id` | Up to 25 active obligation summaries, ordered by `event_date`, then `id`; settlements and cancellation status are loaded only for this page. `order_id` scopes the cancellation editor to the selected order. |
| `GET /businesses/{business_id}/cash-obligations/history` | Optional UUID `cursor` | `200 CashObligationPage` (`items`, `next_cursor`) | Current member of `business_id` | Up to 25 manual expected cash entries, including correction links; ordered by `event_date`, then `id`. |
| `POST /businesses/{business_id}/customers` | `CreateCustomer`, e.g. `{"name":"Shapla Trading"}` + `Idempotency-Key` UUID header | `201 CustomerView` (`id`, `name`) | `owner`, `risk_officer`, or `commercial_lead` | UUID idempotency key scoped to business and actor. Same trimmed name with same key returns original buyer; changed name returns `409 IDEMPOTENCY_CONFLICT`. |
| `POST /businesses/{business_id}/orders` | `CreateOrder` (`extra="forbid"`) + `Idempotency-Key` UUID header | `201 OrderView` | `owner`, `risk_officer`, or `commercial_lead` | Exact retry by same actor and business returns original `201 OrderView`. Same key with different payload returns `409`. |
| `GET /businesses/{business_id}/orders` | Optional `q` and UUID `cursor` | `200 OrderPage` (`items: list[OrderView]`, `next_cursor: UUID \| null`) | Current member of `business_id` | Up to 25 drafts, newest `order_date` first, tie-broken by descending `id`. Read responses include `customer_name`. |
| `GET /businesses/{business_id}/orders/{order_id}` | — | `200 OrderView` | Current member of `business_id` | Safe read. |
| `PATCH /businesses/{business_id}/orders/{order_id}` | `UpdateOrder` (`expected_version` + `CreateOrder` fields; `extra="forbid"`) + `Idempotency-Key` UUID header | `200 OrderView` | `owner`, `risk_officer`, or `commercial_lead` | Atomic command-receipt persistence; exact replay returns original `OrderView` before current-version checks. Key reuse with changed payload returns `409 IDEMPOTENCY_CONFLICT`; stale version or accepted order returns `409`. Returns confirmed orders to `draft`, increments `version`/`input_version`, and preserves prior evidence. |
| `POST /businesses/{business_id}/orders/{order_id}/reopen-for-review` | `ReopenOrder` (`expected_version`; `extra="forbid"`) + `Idempotency-Key` UUID header | `200 OrderView` | `owner`, `risk_officer`, or `commercial_lead` | Atomic command-receipt persistence; exact replay returns original `OrderView` before current-version checks. Key reuse with changed payload returns `409 IDEMPOTENCY_CONFLICT`; stale version returns `409`. Returns an unaccepted `confirmed` order to `draft`, increments `version`/`input_version`, and preserves prior evidence. |
| `GET /businesses/{business_id}/orders/{order_id}/review` | — | `200 OrderReviewView` | Current member of `business_id` | Safe read. Resolves dated opening cash, reserve policy, obligations, provenance, findings, and `snapshot_hash`. |
| `POST /businesses/{business_id}/orders/{order_id}/confirm` | `ConfirmOrderInputs` (`extra="forbid"`) + `Idempotency-Key` UUID header | `200 ConfirmedSnapshotView` | `owner`, `risk_officer`, or `commercial_lead` | Exact retry recovers original `ConfirmedSnapshotView` with UTC-normalized confirmation timestamp. Stale version/revision or hash mismatch returns `409`. |
| `POST /businesses/{business_id}/orders/{order_id}/accept` | `AcceptOrder` (`evaluation_id`; `extra="forbid"`) + `Idempotency-Key` UUID header | `200 OrderAcceptanceView` | `owner` or `risk_officer` | Exact retry or same order+evaluation recovers original `OrderAcceptanceView`. Ineligible or stale evaluation returns `409`. |
| `POST /businesses/{business_id}/orders/{order_id}/evaluations` | `EvaluateOrderRequest` (`extra="forbid"`) + `Idempotency-Key` UUID header | `202 OperationView` | `owner`, `risk_officer`, or `commercial_lead` | Exact retry recovers original `OperationView`. Stale or unconfirmed inputs return `409`. |
| `GET /businesses/{business_id}/orders/{order_id}/operations` | — | `200 list[OperationView]` | Current member of `business_id` | Safe read. Lists durable evaluation operations for the order so interrupted evaluations can be discovered after restart. |
| `GET /businesses/{business_id}/operations/{operation_id}` | — | `200 OperationView` | Current member of `business_id` | Safe read. Recovers durable operation status, lease/retry state, and `evaluation_id`. |
| `POST /businesses/{business_id}/operations/{operation_id}/resume` | — | `202 OperationView` | `owner`, `risk_officer`, or `commercial_lead` | Claims/resumes an interrupted evaluation operation via expiring leases and guarded finalization without overwriting `live_evaluation_id` with stale results. |
| `GET /businesses/{business_id}/orders/{order_id}/coverage-requirement` | — | `200 OrderCoverageRequirementView` | Current member of `business_id` | Computes the required records date and basis against the current review candidate. Returns versions and any blocking input findings. |
| `GET /businesses/{business_id}/evaluations/{evaluation_id}` | — | `200 EvaluationView` | Current member of `business_id` | Returns stored figures, risk and `summary` when present. A withheld result has `decision=needs_input`, `risk_level=review` and no recommended legacy option. |
| `GET /businesses/{business_id}/evaluations/{evaluation_id}/series` | Optional `option_key`, `scenario` | `200 CashSeriesView` | Current member of `business_id` | Safe read. Returns dated cash timeline points for the requested option and scenario. |
| `GET /businesses/{business_id}/orders/{order_id}/bundles` | — | `200 list[BundleView]` | Current member of `business_id` | Safe read. Lists active and historical/superseded bundles and execution receipts for order-scoped approver handoff and receipt discovery. |
| `POST /businesses/{business_id}/orders/{order_id}/bundles` | `PrepareBundleRequest` (`extra="forbid"`) + `Idempotency-Key` UUID header | `201 BundleView` | `owner`, `risk_officer`, or `commercial_lead` | Exact retry returns original `201 BundleView`. Same key with different payload returns `409`. |
| `GET /businesses/{business_id}/bundles/{bundle_id}` | — | `200 BundleView` | Current member of `business_id` | Safe read. Returns saved preview, freshness, approval, and execution receipt if recorded. |
| `POST /businesses/{business_id}/bundles/{bundle_id}/approvals` | `ApproveBundleRequest` (`extra="forbid"`) + `Idempotency-Key` UUID header | `201 ApprovalView` | `owner` or `risk_officer` (with valid step-up grant) | Exact retry recovers original `ApprovalView` without consuming another grant. Stale, expired, or mismatched grant returns `409` or `403`. |
| `POST /businesses/{business_id}/bundles/{bundle_id}/execute` | `ExecuteBundleRequest` (`extra="forbid"`) + `Idempotency-Key` UUID header | `201 ExecutionRunView` | `owner` or `risk_officer` | Exact retry recovers original `ExecutionRunView`. Same key with different payload returns `409`. |
| `GET /businesses/{business_id}/execution-runs/{run_id}` | — | `200 ExecutionRunView` | Current member of `business_id` | Safe read. Returns recorded sandbox execution receipt by run ID. |

### Types, units, dates, nullability, errors, and permissions

- **IDs & roles:** `user_id`, `business_id`, `customer_id`, `order_id`, and `cursor` are UUIDs. `Role` is `"owner" | "risk_officer" | "commercial_lead" | "auditor" | "viewer"`.
- **Search.** `q` is optional and accepts up to 120 Unicode characters without control characters. Blank queries list records. Matching applies NFC normalization and is case-insensitive. `%`, `_` and `!` are literal. Orders match by reference or buyer name, buyers by name, and posted cash by reference or note. Pass `next_cursor` with the same query to load another page. An unknown or out-of-tenant cursor returns `404`.
- **Money units:** `currency` is `"BDT"`. Amounts (`order_value_minor`, `supplier_cost.amount_minor`) are positive BDT minor units encoded as decimal strings matching `^[1-9][0-9]{0,17}$`. Client-supplied cash/reserve fields or JSON numbers are rejected with `422`.
- **Dates & terms:** `order_date`, `delivery_date`, and `supplier_cost.event_date` are ISO calendar dates (`YYYY-MM-DD`). `delivery_date >= order_date` and `supplier_cost.event_date >= order_date`. `payment_days` is a strict integer `0..999` counted from `order_date`, and `order_date + payment_days` must not exceed `9999-12-31`. Actual cash postings (settlements, unallocated cash, standalone cash postings, cheque clearance/return/fee, and settlement corrections) enforce `effective_date <= cash_reference_date()` (Bangladesh calendar `UTC+06:00`); settlement corrections also enforce `effective_date >= original_effective_date`. Expected-date forecasting remains forecastable, and pre-existing future actuals are surfaced for review. `ScenarioSummaryView` separates `first_reserve_shortfall_date` from `first_order_caused_breach_date`.
- **Nullability:** `CreateOrder.supplier_cost` and `OrderView.supplier_cost` are `SupplierCost | null` (optional, default `null`). `OrderPage.next_cursor` is `UUID | null` (`null` when no further page exists). Omit `cursor` for the first page. An empty value or the literal string `null` returns `422`.
- **Auth & caching:** Passwords use Argon2id. Sessions expire after 8 hours absolute or 30 minutes of inactivity. Native clients use Bearer tokens; the web client uses an HttpOnly host-only cookie and in-memory CSRF token. Configure `ORDERFIT_MOBILE_WEB_SESSION_CSRF_KEY` as an independent 32-byte random hex secret and list the exact HTTPS web origin in `ORDERFIT_MOBILE_CORS_ORIGINS`. All `/api/v1/*` responses set `Cache-Control: no-store`.
- **Errors:** Application, request validation, and database errors use `ErrorEnvelope` (`{"error": {"code": "...", "message": "..."}}`). Routing failures such as an unmounted path or unsupported method use FastAPI's `detail` response.
  - `401`: Invalid credentials (generic message), invalid token, or expired session.
  - `403`: Missing business membership or insufficient role (e.g. `ORDER_WRITE_FORBIDDEN` for `auditor`/`viewer` on `POST /orders`).
  - `404`: Unknown resource in an authorized business scope, customer outside the business, or `cursor` outside the current business.
  - `409`: `Idempotency-Key` reused with a different payload.
  - `422`: `INVALID_INPUT` (request validation failure).
  - `429`: Sign-in admission limit reached (includes `Retry-After`).
  - `503`: `DATABASE_UNAVAILABLE`.
- **Client retry handling:** Every write through `mobile/src/lib/api/client.ts` (`mutate`) sends an `Idempotency-Key` UUID header. `useCreateOrder` in `mobile/src/lib/api/hooks.ts` caches the key for the same business and request body across retries and navigation. It clears the key after success or when the first attempt returns `400`, `401`, `403`, `404`, `422`, or `429`. A retry that returns one of those statuses preserves the cached key because an earlier attempt may already have saved the draft.

Example `CreateOrder` request body:

```json
{
  "public_ref": "PO-0841",
  "customer_id": "177ab512-7925-469b-8a28-87e0f9414424",
  "order_date": "2026-11-25",
  "delivery_date": "2026-12-14",
  "payment_days": 45,
  "order_value_minor": "360000000",
  "supplier_cost": {"amount_minor": "90000000", "event_date": "2026-12-01"}
}
```

### Explicit order terms and costs

New drafts and corrections can supply `payment_terms` and `costs` in place of the legacy
`payment_days` and `supplier_cost` fields. Legacy drafts remain readable. Editing a legacy draft in
mobile pre-fills the old receipt date and supplier cost for review before saving explicit terms.
Saving changes increments the input version. Confirm and evaluate the new snapshot to assess it.

- Use either `advance_amount_minor` (a BDT minor-unit string) or `advance_bps` (an integer from 0 to
  10,000). If neither is supplied, the advance is zero. Enter `advance_date` for a positive advance
  and `remaining_date` for a positive remaining balance. Dates are ISO calendar days in order.
- Each cost has an `id` unique within the order, `kind`, `date` and `amount_minor`. Keep a
  `supplier_payment` line, even if its amount is unknown. Specify `null` for unknown or `"0"`
  for no cost. An unknown amount withholds the verdict. A zero amount creates no cash movement.
- The evaluation summary's `current_plan` describes the saved plan. Its headline uses Downside
  and its contractual cash schedule uses Normal. Order listings expose the applicable
  `assessment_status`. Read older assessments through their original evaluation IDs.
- The v1 what-if route uses the order snapshot's format. On explicit terms, a customer delay
  changes the remaining receipt date. A supplier-specific change needs one supplier payment
  line to identify its target.

```json
{
  "public_ref": "PO-841",
  "customer_id": "a63f6905-187b-4cc8-9297-a4a57b6a9d48",
  "order_date": "2026-12-05",
  "delivery_date": "2026-12-10",
  "order_value_minor": "1000000",
  "payment_terms": {
    "advance_bps": 1000,
    "advance_date": "2026-12-07",
    "remaining_date": "2026-12-24"
  },
  "costs": [
    {"id": "supplier", "kind": "supplier_payment", "date": "2026-12-08", "amount_minor": "400000"}
  ]
}
```

### Fit confirmed terms

`POST /api/v1/businesses/{business_id}/orders/{order_id}/fit` is a read-only preview for owners,
risk officers and commercial leads. Send the latest confirmed snapshot ID, input version and
financial revision. Refresh and confirm again after a stale-context `409`.

```json
{
  "snapshot_id": "a63f6905-187b-4cc8-9297-a4a57b6a9d48",
  "expected_input_version": 3,
  "expected_financial_revision": 8,
  "request": {
    "mode": "preview",
    "advance": { "amount_minor": 125000, "date": "2026-12-05" },
    "remaining": { "date": "2027-01-05" }
  }
}
```

Enter exact minor units or basis points for the advance. In `minimum_advance` mode omit
`advance` and optionally provide `advance_date`. Fit returns the frozen policy, saved and proposed
financial summaries, comparisons by scenario, a minimum where requested and notices. Fit labels
figures with currency and the confirmed forecast reference date. Evaluation summaries and Fit
response figures use decimal strings for exact minor units, including cash schedules and series. Invalid
inputs return a `422` with a code and a message. Hypothetical financing is available in preview mode
and creates no commitment. To use a supported proposal, review it in order edit, save, confirm,
then reevaluate the new terms.


### Ask about a confirmed order

`POST /api/v1/businesses/{business_id}/orders/{order_id}/ask` shares Fit's owner, risk officer
and commercial lead access. Ask v2 requires a current confirmed snapshot with explicit payment
terms. Send a question and `context` with `order_id`, `snapshot_id`, `input_version` and
`financial_revision` from the current order review. If supplied, `context.saved_input_hash`
must match the saved engine input. Use `reply_language` of `en`, `bn` or `auto`.

The `agent.ask.v2` response includes answer text, interpretation provenance, changes, notices
and policy warnings. When `status` is `needs_clarification`, echo its `pending` object alongside
the next question. Drop pending data when the order context changes. An authorized stale or
wrong-order context, or a confirmed snapshot using legacy terms, returns HTTP 200 with
`status: rejected` and an error code. The existing `/whatifs` route retains its v1 contract. Access failures
retain the HTTP status. Ask never changes the order, and financing and action requests return
`unsupported`. Template mode works without provider credentials.

The mobile Ask request allows up to 210 seconds for provider retries and calculation;
other mobile requests retain their standard timeout. Network and hosting deadlines may
still end the request earlier. A timeout does not change the order.

## Mobile client inventory

Paths in this table omit `/api/v1`. `{b}` is `business_id`, `{o}` is `order_id`,
`{d}` is `deal_id`, `{e}` is `evaluation_id`, `{f}` is `fork_id`, `{bun}` is
`bundle_id`, `{m}` is `message_id`, and `{r}` is `reply_id`. Every method in
`orderfitApi` (`mobile/src/lib/api/orderfit.ts`) is listed below.

| Workflow | Client call (`orderfitApi.*`) | Method & path | Standalone status | Notes |
|---|---|---|---|---|
| Session | `signUp` | `POST /auth/mobile/signup` | **Available** | Uses `MobileSignUp` / `MobileSessionView` from `mobile-generated-api.d.ts`. |
| Session | `signIn` | `POST /auth/mobile/signin` on native; `POST /auth/web/signin` on web | **Available** | Native stores the Bearer token in SecureStore; web receives an HttpOnly cookie and in-memory CSRF token. |
| Session | `me` | `GET /auth/me` on native; `GET /auth/web/session` on web | **Available** | Web reload restores session and CSRF state from the cookie. |
| Session | `signOut` | `POST /auth/signout` on native; `POST /auth/web/signout` on web | **Available** | Revokes the active session; web logout requires CSRF validation. |
| Overview | `overview` | `GET /businesses/{b}/overview` | Missing | The live home screen links to Orders. The live Cash tab still requests this endpoint. |
| Overview | `business` | `GET /businesses/{b}/profile` | Missing | Used by `useRecordCashEvent` to read `financial_revision`. |
| Orders | `orders` | `GET /businesses/{b}/orders` | **Available** | Uses `OrderPage` from `mobile-generated-api.d.ts`. |
| Orders | `createOrder` | `POST /businesses/{b}/orders` | **Available** | Uses `CreateOrder` / `OrderView` from `mobile-generated-api.d.ts`. |
| Orders | `order` | `GET /businesses/{b}/orders/{o}` | **Available** | Uses `OrderView` from `mobile-generated-api.d.ts`. |
| Orders | `updateOrder` | `PATCH /businesses/{b}/orders/{o}` | **Available** | Uses `UpdateOrder` / `OrderView` from `mobile-generated-api.d.ts`. |
| Orders | `reopenOrder` | `POST /businesses/{b}/orders/{o}/reopen-for-review` | **Available** | Uses `ReopenOrder` / `OrderView` from `mobile-generated-api.d.ts`. |
| Orders (legacy) | `deals` | `GET /businesses/{b}/deals` | Missing | Legacy list; live `Orders` tab uses `orders`. |
| Orders (legacy) | `deal` | `GET /businesses/{b}/deals/{d}` | Missing | Legacy detail; live `deals/[id]` uses `order`. |
| Orders (legacy) | `createDeal` | `POST /businesses/{b}/deals` | Missing | Replaced by `createOrder` on `deals/new`. |
| Orders (legacy) | `writeDeal` | `PATCH /businesses/{b}/deals/{d}` | Missing | Replaced by `updateOrder` on `StandaloneOrderDraft`. |
| Orders (legacy) | `reopen` | `POST /businesses/{b}/deals/{d}/reopen-for-review` | Missing | Replaced by `reopenOrder` on `StandaloneOrderDraft`. |
| Review & verdict | `orderReview` | `GET /businesses/{b}/orders/{o}/review` | **Available** | Uses `OrderReviewView` from `mobile-generated-api.d.ts`. |
| Review & verdict | `confirmOrder` | `POST /businesses/{b}/orders/{o}/confirm` | **Available** | Uses `ConfirmOrderInputs` / `ConfirmedSnapshotView` from `mobile-generated-api.d.ts`. |
| Review & verdict | `evaluateOrder` | `POST /businesses/{b}/orders/{o}/evaluations` | **Available** | Evaluates a confirmed order and persists an operation receipt. |
| Acceptance | `acceptOrder` | `POST /businesses/{b}/orders/{o}/accept` | **Available** | Records a safe order on its original terms and projects its scheduled flows. |
| Review & verdict | `mobileEvaluation` | `GET /businesses/{b}/evaluations/{e}` | **Available** | Returns the persisted evaluation and counter-terms. |
| Review & verdict | `catalogue` | `GET /businesses/{b}/evaluations/{e}/catalogue` | Missing | Governed by EN-08. |
| Review & verdict | `mobileSeries` | `GET /businesses/{b}/evaluations/{e}/series` | **Available** | Returns dated points for an option and scenario. |
| Review & verdict | `mobileOperation` | `GET /businesses/{b}/operations/{id}` | **Available** | Reads the durable operation status. |
| Review & verdict | `orderOperations` | `GET /businesses/{b}/orders/{o}/operations` | **Available** | Lists durable evaluation operations for the order for recovery after restart. |
| Review & verdict | `resumeOperation` | `POST /businesses/{b}/operations/{id}/resume` | **Available** | Resumes an interrupted evaluation operation via expiring leases. |
| Review & verdict (legacy) | `review` | `GET /businesses/{b}/deals/{d}/review` | Legacy binding | Superseded by `orderReview` (`GET /businesses/{b}/orders/{o}/review`). |
| Review & verdict (legacy) | `confirm` | `POST /businesses/{b}/deals/{d}/confirm` | Legacy binding | Superseded by `confirmOrder` (`POST /businesses/{b}/orders/{o}/confirm`). |
| Review & verdict (legacy) | `evaluate` | `POST /businesses/{b}/deals/{d}/evaluations` | Legacy binding | Superseded by `evaluateOrder` (`POST /businesses/{b}/orders/{o}/evaluations`). |
| Review & verdict (legacy) | `evaluation` | `GET /businesses/{b}/evaluations/{e}` | Legacy binding | Superseded by `mobileEvaluation`; uses legacy `EvaluationResultV1` in `useEvaluation`. |
| Review & verdict (legacy) | `series` | `GET /businesses/{b}/evaluations/{e}/series` | Legacy binding | Superseded by `mobileSeries`; uses legacy `Series` in `useSeries`. |
| Review & verdict (legacy) | `operation` | `GET /businesses/{b}/operations/{id}` | Legacy binding | Superseded by `mobileOperation`; uses legacy `Operation` in `pollOperation`. |
| What-if | `fork` | `POST /businesses/{b}/deals/{d}/whatifs` | Missing | — |
| What-if | `whatif` | `GET /businesses/{b}/whatifs/{f}` | Missing | — |
| What-if | `applyWhatif` | `POST /businesses/{b}/whatifs/{f}/apply` | Missing | — |
| Message draft & review | `draft` | `POST /businesses/{b}/deals/{d}/drafts` | Missing | First milestone targets one deterministic customer email. |
| Message draft & review | `preparation` | `GET /businesses/{b}/deals/{d}/preparation` | Missing | — |
| Message draft & review | `messages` | `GET /businesses/{b}/deals/{d}/messages` | Missing | — |
| Message draft & review | `reviewMessage` | `POST /businesses/{b}/messages/{m}/review` | Missing | — |
| Approval & dispatch | `mobileOrderBundles` | `GET /businesses/{b}/orders/{o}/bundles` | **Available** | Lists active and historical/superseded bundles and execution receipts for the order. |
| Approval & dispatch | `mobilePrepareBundle` | `POST /businesses/{b}/orders/{o}/bundles` | **Available** | Returns the exact sandbox email and bundle hash. Requires an `Idempotency-Key`. |
| Approval & dispatch | `mobileBundle` | `GET /businesses/{b}/bundles/{bun}` | **Available** | Reads the saved preview, freshness, approval and execution receipt, if recorded. |
| Approval & dispatch | `mobileStepUp` | `POST /auth/step-up` | **Available** | Verifies the password and issues a short-lived grant for the exact bundle and Bearer session. |
| Approval & dispatch | `mobileApproveBundle` | `POST /businesses/{b}/bundles/{bun}/approvals` | **Available** | Requires an `Idempotency-Key` and consumes a valid grant to record approval. Exact retries return the saved approval. |
| Approval & dispatch | `mobileExecuteBundle` | `POST /businesses/{b}/bundles/{bun}/execute` | **Available** | Uses `ExecuteBundleRequest` / `ExecutionRunView` from `mobile-generated-api.d.ts` in `approve.tsx`. |
| Approval & dispatch | `mobileExecutionRun` | `GET /businesses/{b}/execution-runs/{id}` | **Available** | Uses `ExecutionRunView` from `mobile-generated-api.d.ts` in `approve.tsx`. |
| Approval & dispatch (legacy) | `execute` | `POST /businesses/{b}/bundles/{bun}/execute` | Legacy binding | Superseded by `mobileExecuteBundle`. |
| Approval & dispatch (legacy) | `execution` | `GET /businesses/{b}/execution-runs/{id}` | Legacy binding | Superseded by `mobileExecutionRun`. |
| Approval & dispatch (legacy) | `prepareBundle` | `POST /businesses/{b}/deals/{d}/bundles` | Legacy binding | Superseded by `mobilePrepareBundle`. Used by legacy `useApproveAndExecute`. |
| Approval & dispatch (legacy) | `stepUp` | `POST /auth/step-up` | Legacy binding | Superseded by `mobileStepUp`. Used by legacy `useApproveAndExecute`. |
| Approval & dispatch (legacy) | `approve` | `POST /businesses/{b}/bundles/{bun}/approvals` | Legacy binding | Superseded by `mobileApproveBundle`. Used by legacy `useApproveAndExecute`. |
| Reply thread | `intakeReply` | `POST /businesses/{b}/deals/{d}/replies` | Missing | Out of scope for first live milestone. |
| Reply thread | `reviewReply` | `POST /businesses/{b}/deals/{d}/replies/{r}/review` | Missing | Out of scope for first live milestone. |
| Cash | `cashFlow` | `GET /businesses/{b}/cash-flow` | Missing | Legacy chart. Live Cash reads the dated obligations and cash postings below. |
| Cash | `cashEvents` | `GET /businesses/{b}/cash-events` | Missing | Receipt & cheque lifecycle is BE-10 (gated by EN-07). |
| Cash | `createCashEvent` | `POST /businesses/{b}/cash-events` | Missing | Receipt & cheque lifecycle is BE-10. |
| Cash | `useCashObligationHistory` | `GET /businesses/{b}/cash-obligations/history` | **Available** | Cursor-paged active and superseded manual expected obligations with linked correction history. |
| Cash | `useSaveCashEntry` | `POST /businesses/{b}/cash-obligations`, `POST /businesses/{b}/cash-obligations/{id}/corrections` | **Available** | Records or replaces a standalone expected receivable or payable. |
| Cash | `useSaveCashEntry` | `POST /businesses/{b}/cash-postings`, `POST /businesses/{b}/cash-postings/{id}/reversals` | **Available** | Records or reverses an actual dated cash entry. |
| Home and Cash | Shared cash forecast | `GET /businesses/{b}/cash-forecast` | **Available** | Normal headline, Downside and Severe stresses, engine-provided reserve metrics and coverage wording. |
| Cash | `cashSettings`, `saveCashSettings` | `GET/PATCH /businesses/{b}/cash-settings` | **Available** | Dated opening cash and active reserve in More > Settings. |
| Cash | Opening balance editor | `GET /businesses/{b}/cash-settings/opening-reconciliation` | **Available** | Pre-cutoff actuals are reviewed before saving a replacement opening balance. |
| Cash | Expected date editor | `GET/POST /businesses/{b}/obligations/{id}/date-revisions` | **Available** | Reads immutable forecast date history and records a revised date with reason, latest revision and an idempotency key. |
| Cash | `constraints` | `GET /businesses/{b}/constraints` | Missing | Reserve policy read. |
| Records | `searchCustomers` | `GET /businesses/{b}/customers/search` | **Available** | Shared by `deals/new`, the order editor, and `more/customers`. The original array endpoint remains available for API consumers. |
| Records | `createCustomer` | `POST /businesses/{b}/customers` | **Available** | The Add buyer form is shared by order entry and the customer register. |
| Records | `payees` | `GET /businesses/{b}/payees` | Missing | — |
| Records | `offers` | `GET /businesses/{b}/financing-offers` | Missing | — |
| Records | `members` | `GET /businesses/{b}/members` | Missing | — |
| Records | `audit` | `GET /businesses/{b}/audit` | Missing | — |
| Records | `notifications` | `GET /businesses/{b}/notifications` | Missing | — |

### Applink client inventory (`mobile/src/lib/api/applink.ts`)

Applink routes are mounted in [`backend/orderfit_mobile/api/routes/applink.py`](../../backend/orderfit_mobile/api/routes/applink.py) (`/api/v1/applink/*`) and [`backend/orderfit_mobile/applink/callbacks.py`](../../backend/orderfit_mobile/applink/callbacks.py) (`/applink/callbacks/*`) under [`APPLINK-INTEGRATION.md`](APPLINK-INTEGRATION.md) (`SD-02`), gated by `SD-01` pricing (`409 APPLINK_PRICE_TBD` while `"TBD"`) and provider configuration (`503 APPLINK_UNAVAILABLE` for Pro signup):

- `subscription`: `GET /applink/subscription` for the selected business. Plan uses the local
  mirror and recovers the requesting owner's pending OTP attempt from this response.
- `requestSubscriptionOtp`: `POST /applink/subscription/otp`. The owner submits the current
  accepted terms version and billing number.
- `verifySubscriptionOtp`: `POST /applink/subscription/otp/verify`. The app returns to Plan
  and refreshes until the mirror shows the carrier outcome.
- `unsubscribe`: Owner-only `POST /applink/subscription/cancel` with the selected business
  and UUID idempotency key. Plan uses `cancel_available` to show the action and polls the local
  mirror through `CANCEL_PENDING`. A replacement requires `UNREGISTERED` and fresh consent and OTP.
- `startCharge`: `POST /applink/charges`
- `confirmCharge`: `POST /applink/charges/{chargeId}/otp`
- `charge`: `GET /applink/charges/{chargeId}`
- Backend-only alert & callback routes: `POST /api/v1/applink/alerts/sms`, `POST /applink/callbacks/sms/mo`, `POST /applink/callbacks/sms/delivery-report`, `POST /applink/callbacks/ussd`, `POST /applink/callbacks/subscription/notification`, `POST /applink/callbacks/caas/notification`.

## Screen binding status and mock-only capabilities

### Screens using standalone bindings (`mobile-generated-api.d.ts`)

- `mobile/src/lib/auth/session.tsx`, `mobile/src/app/sign-in.tsx`, & `mobile/src/app/select-business.tsx`: `signIn`, `me`, `signOut` (`MobileSession`, `MobileSessionView`); supports multi-business membership selection/switching (clearing React Query cache and navigation state at business boundaries) and offline-first local sign-out with generation guard.
- `mobile/src/app/sign-up.tsx`: `signUp` (`POST /auth/mobile/signup`) creates the account, business, optional `cash_settings`, and initial owner membership in one transaction, enforces `business_name` validation (`422`) and signup rate limits (`429`), and omits the unused `full_name` input. It returns HTTP 201 with `SessionView`. The user signs in separately.
- `mobile/src/app/(app)/(tabs)/orders.tsx` -> `mobile/src/components/StandaloneOrders.tsx`: `orders` (`OrderPage`) in live mode.
- `mobile/src/app/(app)/deals/new.tsx`: `createOrder` (`CreateOrder`, `OrderView`), `searchCustomers` (`CustomerPage`), and `createCustomer` (`CreateCustomer`, `CustomerView`) in live mode.
- `mobile/src/app/(app)/deals/[id]/index.tsx` -> `mobile/src/components/StandaloneOrderDraft.tsx`: `order`, `updateOrder`, `reopenOrder` (with persisted `order-command-store.ts` idempotency keys), `orderReview`, `confirmOrder`, `evaluateOrder`, `orderOperations`, `mobileOperation`, `resumeOperation`, `mobileEvaluation`, `mobileSeries`, `acceptOrder`, `mobileOrderBundles`, and `mobilePrepareBundle` in live mode; separates `first_reserve_shortfall_date` from `first_order_caused_breach_date` and builds bookkeeper share text from the persisted evaluation with currency and timestamp.
- `mobile/src/app/(app)/deals/[id]/approve.tsx`: `LiveApprove` uses standalone `mobileOrderBundles`, `mobileBundle`, `mobileStepUp`, `mobileApproveBundle`, `mobileExecuteBundle`, and `mobileExecutionRun` to discover prepared bundles and sandbox receipts from the Order (without requiring `bundleId` in URL params) and blocks approval on superseded bundles.
- `mobile/src/app/(app)/more/settings.tsx`: `cashSettings` and `saveCashSettings` (`CashSettingsView`, `CashSettingsUpdate`) in live mode (still also calls legacy `constraints` and mock-only advance policy).
- `mobile/src/app/(app)/more/[kind].tsx`: `customers` uses `searchCustomers` and `createCustomer`.
- `mobile/src/app/(app)/(tabs)/index.tsx`: In live mode, links directly to `/orders` without calling `overview` or `deals`.

### Screens and components using compatibility types (`screen-types.d.ts`)

- `mobile/src/app/(app)/(tabs)/cash.tsx`: Live mode uses standalone obligations, cash postings, settlements, and standalone cash-entry/cheque commands. The mock Cash view retains `cashFlow`, `cashEvents`, `createCashEvent` and `overview`.
- `mobile/src/app/(app)/deals/[id]/negotiate.tsx`: `deal`, `evaluation`, `series`, `messages`, `draft` (plus mock-only `OrderFitting`).
- `mobile/src/app/(app)/deals/[id]/thread.tsx`: `PreparedMessage`, `ReplyView`, `deal`, `preparation`, `intakeReply`, `reviewReply`, `operation`.
- `mobile/src/app/(app)/more/[kind].tsx`: `payees`, `offers`, `members`, `audit`, `notifications`.
- `mobile/src/app/(app)/more/messages.tsx`: `deals`.
- `mobile/src/app/(app)/more/settings.tsx`: `constraints` (alongside standalone `cashSettings` / `saveCashSettings` and mock-only advance policy).
- `mobile/src/components/OrderReview.tsx`: `DealView`, `review`, `confirm`, `evaluate`, `operation`.
- `mobile/src/components/CashChart.tsx`, `mobile/src/components/CashResult.tsx`: `SeriesPoint`.
- `mobile/src/lib/status.ts`, `mobile/src/lib/mock/data.ts`: legacy `DealView` and mock fixture types.

### Mock-only capabilities (no live endpoint)

- **Order Fitting** (`mobile/src/lib/mock/order-fitting.ts`, `mobile/src/components/OrderFitting.tsx`, `orderFittingAvailable = isMock`): `useRecommendedTerms`, `useFitOrder`, `useEvaluateFitPlan`, `useFitPreview`, `useSavedFitPlan`, `useSaveFitPlan`. Live mode displays `fitUnavailable`.
- **Business Advance Policy** (`mobile/src/lib/mock/policy-store.ts`, `mobile/src/app/(app)/more/settings.tsx`, `mobile/src/app/sign-up.tsx`): `useAdvancePolicy`, `useSaveAdvancePolicy`, `saveSignupPolicy`.

## Generating TypeScript declarations

From `backend/`, export the standalone OpenAPI schema and regenerate
`mobile/src/lib/api/mobile-generated-api.d.ts`:

```sh
uv run --locked python -c "from orderfit_mobile.api.main import app; import json; from pathlib import Path; Path('.venv/mobile-openapi.json').write_text(json.dumps(app.openapi()), encoding='utf-8')"
npm exec --yes --package=openapi-typescript@7.10.1 -- openapi-typescript .venv/mobile-openapi.json -o ../mobile/src/lib/api/mobile-generated-api.d.ts
```

Generate declarations from the current checkout and review the diff against the changed API routes. `mobile/src/lib/api/screen-types.d.ts` supplies the older
screen bindings; migrate each screen to `mobile-generated-api.d.ts` alongside
its backend slice.

## Remaining contract work

### Review and verdict

On installed mobile clients, an interrupted edit or reopen leaves its exact command in SecureStore under the signed-in account, business and Order. Reopen the Order and retry the saved command to recover its receipt. A stale command with no committed receipt requires refreshing the review before creating another command. Expo Web keeps pending commands in memory for the current page, so a browser reload clears pending edit and reopen commands. Evaluation operations remain discoverable from the Order on both clients and can resume once the server lease expires.

Review resolves a dated opening balance with its recorded source, existing
obligations, and a reserve policy revision from the business. Confirmation binds
the order revision and those exact inputs. Changes to terms, opening cash,
obligations, or reserve require fresh review. An exact confirmation retry
still returns its original receipt after the inputs change.
The coverage requirement read returns `input_version`, `financial_revision`,
and a `requirement` with the engine's `required_through`, `required_by`,
`covered_through`, `status` and `blocking`. If the order cannot be assessed,
check its `findings`. The confirmed snapshot freezes the records statement and
its attribution. Missing coverage still permits an evaluation and the operation
succeeds if figures are available. Inspect `summary.status`, `summary.verdict`
and `summary.coverage`. A withheld result cannot be accepted. Historical
evaluations may have a null `summary`.
An exact evaluation retry returns the same operation and resumes work if it
was interrupted. Review blocks confirmation for payment terms beyond 365 days
and engine dates outside 2000–2100. Supplier payments stay on their confirmed
dates. Evaluation responses include deposit and stress assumptions.

### First sandbox approval

Prepare one customer email from a current, feasible engine option using a
deterministic template. Show the recipient, channel, and complete preview.
The demo uses the owner role and a synthetic email address. Server authorization
must enforce the applicable approval policy independently of the screen.

| Boundary | Expected behavior |
|---|---|
| Bundle | Bind business, order and financial revisions, evaluation and option, recipient, exact content, purpose, expiry, and sandbox mode. |
| Password step-up | Check the current session, approver permission, password, and bundle freshness. Issue a short-lived grant bound to this user, session, business, purpose, and bundle. |
| Approval | Consume the grant in the same transaction that records the approval. Reuse the original approval for an exact retry. Reject stale, expired, or cross-business grants. |
| Sandbox dispatch | Check that the exact approved bundle is still current. Persist one simulated dispatch receipt and audit evidence. Two retries must recover the same dispatch. |

Dispatch requires an owner or risk officer and a UUID `Idempotency-Key`. Supply
`approval_id`, `bundle_hash`, `expected_version`, `expected_input_version` and
`expected_financial_revision` from the approved bundle. Success returns HTTP 201
with the recorded execution, including its run ID, approval ID, original message,
and sandbox receipt. The simulated transport is `none`.

After a timeout, read the bundle by ID and inspect its nullable `execution` field.
If still unknown, retry with the original key and payload. Requests that match
the recorded dispatch return the original run even if the bundle later becomes
stale or expires. Reusing the key that recorded a run with a different payload
returns HTTP 409 `IDEMPOTENCY_CONFLICT`. Business members can also read the
receipt directly with its run ID.

The phone needs distinct states for ready to review, approved, dispatch pending,
and dispatch recorded. If the dispatch outcome is unknown after a timeout, read
the saved run before enabling a new action. The negotiation and approval screens
must show the same channel.
# Business cash settings

Signup accepts optional `cash_settings` with either or both of these records:

- `opening_cash`: `amount_minor`, `as_of_date`, `source`.
- `reserve_policy`: `min_reserve_minor`, `effective_date`, `source`.

For example, `{"opening_cash":{"amount_minor":"1250000","as_of_date":"2026-11-25","source":"Cash ledger"},"reserve_policy":{"min_reserve_minor":"500000","effective_date":"2026-11-25","source":"Owner policy"}}` records BDT 12,500.00 and BDT 5,000.00. Signup persists the provided records in the account creation transaction.

`GET /api/v1/businesses/{business_id}/cash-settings` returns both records (null when unavailable) and `financial_revision` to business members. `PATCH` at the same path requires owner or risk officer authority, `expected_financial_revision`, and at least one setting. Omitted or null opening cash and reserve records leave those settings unchanged.

The order policy fields are `max_advance_bps` (integer from 0 to 10,000) and `reserve_buffer_minor`
(nonnegative BDT minor units as a decimal string). Omission preserves the saved value. Explicit
`null` clears the limit, while a zero advance cap permits only a zero advance. Changes are audited,
advance the financial revision and invalidate prior confirmations. A confirmed order stores a copy of
the policy for assessment. Downside governs the headline and eligibility, and the cash schedule
retains the Normal scenario's contractual dates.
An owner may also send `"records_coverage":{"complete_through":"2027-01-27"}`.
Use a valid calendar date from 2000 through 2100. Sending `complete_through:null`
clears the statement. Omitting `records_coverage` preserves it. A change records
the owner and timestamp, advances the financial revision, and invalidates active
decisions. A risk officer's mixed request containing coverage fails as a whole. A stale revision returns 409. An identical save at the current revision has no financial side effects. After an uncertain response, reload the saved settings before retrying.

Use `opening-reconciliation?cutoff=YYYY-MM-DD` before replacing opening cash. For every posting strictly before the cutoff, send its ID and either `included` (already reflected in the reported balance) or `apply` (add its signed movement to the balance used by the engine). The reported amount stays unchanged. Cutoff-day postings remain dated movements. A newly recorded backdated posting blocks confirmation until reviewed. Outstanding principal is independent of these posting dispositions.

Date revision reads are scoped to members. Owners and risk officers write an expected date later than the original due date, a reason and the latest revision number (zero for the first write). The original due date and settlement history remain visible. Cash uses the Bangladesh calendar date. Order review uses the later of that date and the order date, and records it as `forecast_reference_date` in the confirmed snapshot. A new confirmation must match the current review hash. A confirmed forecast remains current through its earliest scheduled obligation date, inclusive, provided its financial and order revisions still match. When that date passes, evaluation and pending actions require a refreshed confirmation. Earlier snapshots retain their original order-date forecast evidence. Overdue incoming amounts need a current revised date to enter the forecast. Overdue outgoing amounts fall due on the forecast reference date until a later date is agreed.

Amounts are unsigned minor-unit strings with up to 18 digits, including zero. JSON numbers, negative amounts, malformed calendar dates, and blank sources are rejected with 422. Dates use YYYY-MM-DD. Sources are trimmed and limited to 240 characters. The effective date of the active reserve and the opening cash date are checked against the order date by the existing review rules.

A changed reserve retires the previous active rows and creates a new revision. Existing financial revision triggers invalidate current review and evaluation pointers while preserving historical snapshots. The cash settings are separate from the customer advance-payment policy.
### Accept original order terms

`POST /businesses/{b}/orders/{id}/accept` records an internal commitment. It requires owner or risk-officer membership, a UUID `Idempotency-Key`, and a body such as `{"evaluation_id":"0d77c09d-a3ae-4a01-97a4-870a154b45ee"}`.
The evaluation must match the order's current confirmed snapshot, input version, financial revision, and forecast date. An order without explicit saved terms needs updated terms, confirmation, and a fresh evaluation. These cases return `409 STALE_EVALUATION`. A current assessment requires a final stored summary and an eligible saved plan. An ineligible plan, unresolved prior payment, or unsupported schedule returns `409 ORDER_TERMS_INELIGIBLE`. Other roles receive 403.

The response is the saved acceptance receipt with order and evaluation UUIDs and the UTC acceptance timestamp. Exact retries recover that receipt. The same order and evaluation can also recover the receipt with a new key after an app restart. An order can be accepted once. One transaction records the receipt, order transition, audit entry, and one Cash obligation per positive line in the saved Normal schedule. Each obligation keeps its schedule line identity and contractual date. The new obligations invalidate competing evaluations through the existing financial revision. Acceptance creates outstanding commitments.

### Settlements and shared cash postings

- `GET /businesses/{b}/obligations` returns business-scoped receivables and payables (`ObligationSummaryView[]`) with original `due_date`, `original_amount_minor`, `settled_minor`, `remaining_minor`, `status` (`open`, `partial`, `settled`), and chronological `settlements`.
- `GET /businesses/{b}/cash-postings` returns immutable actual cash movements (`CashPostingView[]`, `kind`: `settlement`, `unallocated`, `cash_entry`, `cheque_clearance`, `cheque_return`, `cheque_fee`) shared across settlements, cheque clearance, and actual cash entries. The browser register uses `GET /businesses/{b}/cash-postings/search` with optional `q` and UUID `cursor`. It returns up to 25 rows with `reversed` and `next_cursor`, sorted by descending `effective_date`, `created_at`, then `id`. Obligation settlement rows expose `cash_posting_kind` for cheque-specific actions.
- `POST /businesses/{b}/obligations/{id}/settlements` (`owner`/`risk_officer`, UUID `Idempotency-Key`) records a partial or full settlement (`amount_minor > 0`, `effective_date`, optional `reference`/`note`). Inside the business lock, it rechecks `remaining_minor` and rejects over-allocations with `409 OVER_ALLOCATION` (including concurrent requests). Settlement, cash posting, financial revision bump, and audit evidence commit together.
- `POST /businesses/{b}/cash-postings/unallocated` (`owner`/`risk_officer`, UUID `Idempotency-Key`) records actual excess or unallocated cash separately (`direction`, `amount_minor > 0`, `effective_date`).
- `POST /businesses/{b}/settlements/{id}/corrections` (`owner`/`risk_officer`, UUID `Idempotency-Key`) records a linked correction (`corrected_amount_minor`, `effective_date`, non-empty `reason`) pointing to the original settlement and `cash_posting`, preserving the original posting in history and adjusting `remaining_minor` consistently.
- Effective cash postings (`effective_date >= opening_cash.as_of_date`) are counted once as confirmed baseline cash movements in `order_review` and `compute_order_evaluation`, while obligations feed only their `remaining_minor` on their original `due_date`. Effective cash changes bump `financial_revision` and invalidate prior confirmed reviews and evaluations.


### Standalone cash entry and correction

- Business members can read cursor-paged `GET /businesses/{b}/cash-obligations/history` and the shared cash-posting search endpoint. Manual expected obligations include original amounts and due dates plus `corrects_obligation_id`, `superseded_by_id`, `superseded_by_reason`, `correction_reason` and recorded actor/time. The existing `GET /businesses/{b}/obligations/search` returns cursor-paged active balances and settlement history. The unpaged `/cash-obligations` and `/obligations` routes remain for older API clients; new clients must use the paged routes.
- Owners and risk officers can post a new expected obligation with `direction` (`in` or `out`), positive BDT minor-unit string `amount_minor`, calendar `due_date`, `description` (240 chars), and `source` (120 chars). A correction supplies the same full entry plus `reason` (240 chars). The prior row stays in history and its replacement contributes to the next review with expected certainty. Replacing a superseded obligation or one with settlement history or a pending cheque returns `409 OBLIGATION_CORRECTION_CONFLICT`.
- A posted movement requires `direction`, `amount_minor`, `effective_date`, and a nonblank source in `reference` (120 chars). For example, `{"direction":"out","amount_minor":"325000","effective_date":"2026-12-02","reference":"Bank statement line 19"}` records BDT 3,250.00 out. A reversal requires `effective_date` on or after the original, `reference`, and `reason`. It creates a full opposite posting linked to the original. A second command for a reversed posting returns `409 POSTING_ALREADY_REVERSED`. Use settlement corrections for settlement postings.
- Writes accept UUID `Idempotency-Key` headers and return `201`, including exact replays. Reusing a key for different cash-posting input or different manual-obligation input under the same business/actor and respective command family returns `409 IDEMPOTENCY_CONFLICT`. Amounts use 1–18 positive decimal digits, dates use `YYYY-MM-DD` within 2000–2100, and unknown fields or invalid values return `422`. Successful entries, corrections, and reversals change the financial revision atomically with audit evidence.

### Cheque status and confirmed cash

Record a receivable-linked cheque with a positive BDT amount in minor units, a receipt date and a cheque reference unique to that receivable. The pending cheque shares the receivable's due date and outstanding amount. A received cheque can be deposited or dishonoured. A deposited cheque can be cleared or dishonoured. A cleared cheque can be dishonoured after the bank debits it back. Dates cannot precede the last transition.

Clearance posts the full dated credit and allocates only the unpaid principal under the same business lock used for settlements. A linked replacement payment uses that allocation rule regardless of which credit is recorded first. Excess remains in the actual cash ledger with the amount to reconcile. A reversal requires a bank reference, posts the dated debit, and reverses only the original cheque allocation. An optional bank fee requires its own amount, actual debit date and evidence reference. Transition retries return the original history as of that command.

The review projection assigns pending cheques a named share of their receivable forecast. A pre-clearance return removes that named share through the EN-07 engine input while the obligation remains outstanding in Cash. A returned credit remains in historical cash as a credit and a dated debit. Fees and reversals enter the engine projection once. A separate dated recovery or replacement payment must have its own evidence. The Cash view reads back the saved status history, underlying postings and any allocation excess.
