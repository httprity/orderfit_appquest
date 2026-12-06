# OrderFit mobile prototype integration

The integration branch starts from fetched `origin/main` at `9694fe21` and imports the three prototype sources from `origin/UX-Prototype` at `5d9b4662`. Target client is `mobile/`, using Expo SDK 58 and Expo Router. The existing Orders → Cash check and standalone order review routes are still active. The contract gaps below trigger the implementation guide's stop rule in §§0 and 2. Neither backend nor web source changed. The original checkout's local edits stay on that checkout.

## Inspection (§1)

Mobile paths below are relative to `mobile/`. API paths are relative to `/api/v1/businesses/{business}`, except where stated.

| # | Files, components or hooks | Current fields and behavior |
|---|---|---|
| 1 | Root and mobile `AGENTS.md`, AppQuest README and ROLES, development guide and context skill | Mobile only. SDK and Router are ~58. Reviewed the [versioned SDK reference](https://docs.expo.dev/versions/v58.0.0/) and [SDK 58 Router reference](https://docs.expo.dev/versions/v58.0.0/sdk/router/). The tracker already lists FE-05 and FE-08 in review. No task was started or marked done. |
| 2 | `src/app/(app)/(tabs)/orders.tsx`, `StandaloneOrders.OrderRegister`, `deals/[id]/index.tsx`, `StandaloneOrderDraft`, `negotiate.tsx`, `approve.tsx`, `thread.tsx`, `CashResult.CalculationDetails`, `plan/pay.tsx`, `ConsultButton` | `useOrders` or `useDeals` opens the saved `id`. Standalone badges read `assessment_status`. The mock detail's three tabs use `useEvaluation`, `useSeries` and `useFitPreview`. Standalone embeds Fit and Ask. Mock full calculation is an existing sheet. The report route takes `evaluationId` and calls OrderFit's backend report APIs. Consultation uses the existing snapshot flow. |
| 3 | `src/lib/api/hooks.ts`, `orderfit.ts`, `mobile-generated-api.d.ts`, backend `contracts/financial_views.py` | `useStandaloneOrderReview` supplies `confirmed_snapshot`, `latest_evaluation_id`, `input_version`, `financial_revision` and order `payment_terms`, `order_value_minor`, `delivery_date`. `useMobileEvaluation` reads `summary.status` (safe/adjust/unsafe/not_safe/review), `summary.verdict` (finality) and `current_plan.headline` (`lowest_cash_minor`, `above_reserve_minor`, `extra_cash_needed_minor`, `first_shortfall_date`, `reserve_protected`). `useMobileSeries` supplies per-day baseline/candidate trough, close and reserve for a stored evaluation. Keep legacy and withheld results distinguishable. The authoritative headline is typically Downside. |
| 4 | `ConfirmedOrderFit`, `src/lib/api/fit.ts` `previewOrderFit`, backend `api/routes/whatifs.py` and `contracts/fit.py` | `POST /orders/{id}/fit` via `mutate`. Context is `snapshot_id`, `expected_input_version`, `expected_financial_revision`. Preview supports `advance.bps` or exact `amount_minor`, `advance.date`, `remaining.date`, and `cost_dates`. Response returns `source_input_hash`, `result.current_plan.advance_minor` and `remaining_minor` after the call. Engine rounds in minor units. Invalid inputs return 422. Stale snapshots are rejected. No synchronous server quote or latency guarantee. |
| 5 | `ConfirmedOrderFit.FitFigures`, `FitPreviewResponse.minimum_advance`, backend `engine/fitting.py` and `engine/integration.py` | `mode: minimum_advance` returns policy and financial minimums (`within_policy_minor`, `financial_minor`, display bps, `advance_date`, `proven_minimum`, `minimum_is_lower_bound`, `status`, `result_kind`, `reason`). Display bps can represent a rounded exact amount. Use exact returned terms when displaying the minimum. No guaranteed whole-percentage equivalent or best-case 100% reserve gap in minimum mode. Where explicitly infeasible, the guide permits generic text. |
| 6 | `CashSettingsFields`, `src/lib/api/cash-settings.ts`, `ConfirmedOrderFit`, backend `engine/status.py` and `services/order_acceptance.py` | Owner/risk officer settings define `max_advance_bps` and other policy constraints. Fit returns frozen `policy.max_advance_bps` and plan `policy_compliant` plus `policy_violations`. Use those separately from `financial_risk` and `headline.reserve_protected`. The server validates saved-term `eligible_to_accept`, which includes policy violations in the engine's eligibility reasons. Runtime rejection was not verified here. |
| 7 | `src/lib/api/hooks.ts` `useRole` / `canApprove`, session membership, backend `api/routes/orders.py` and `api/routes/whatifs.py` | The server-supplied membership role permits only owner and risk officer to accept. Fit and Ask additionally permit commercial lead. Viewer and auditor reads do not grant exploration. Route guards return 403 for excluded roles. This limits §9's promise about users who can view but cannot approve. |
| 8 | `StandaloneOrderDraft` `acceptOrder` sheet, `useAcceptOrder`, `orderfitApi.acceptOrder`, backend `services/order_acceptance.py`; `deals/[id]/approve.tsx` | **Accept order** posts `evaluation_id` and an idempotency key to `/orders/{id}/accept`. It records immutable acceptance, planned obligations and audit evidence, with no external dispatch. It requires the current persisted evaluated snapshot and saved terms. Mock Approve and standalone bundle step-up/approval/dispatch are separate existing workflows. Fit returns no stored evaluation to approve for an unsaved draft. |
| 9 | `ConfirmedOrderAsk`, `src/lib/api/ask.ts` `askConfirmedOrder`, generated `MobileAskResponse`, backend `contracts/ask.py` and `agent/ask_contracts.py` | `POST /orders/{id}/ask` uses order + snapshot + input version + financial revision, optional `saved_input_hash` and `pending`. `status`, `clarification`, `options`, `error` and `provenance.interpretation` identify outcomes. Generated response includes `original`, `hypothetical` and `comparisons` that the handwritten client type omits. No draft-context argument or matching mock chat API. Question max 1,000 characters. No dedicated request-rate limit confirmed in the reviewed route and service. |
| 10 | `src/app/_layout.tsx`, `useFitPreview`, `useSavedFitPlan`, `ConfirmedOrderAsk` | React Query clears on session/business scope changes. Mock fit preview already has a business/order key. Standalone Fit/Ask state is local and Ask resets when closed. A transcript needs an order- and session-scoped owner and late-response context guard. |
| 11 | `src/constants/theme.ts` and `src/components/ui` | Map brand to `light.accent`, `accentInk`, `accentSoft` and `onAccent`. State surfaces use the light green/amber/red tokens. Use existing `fonts`, `radius`, `layout` and `Screen`, `StickyBar`, `Button`, `Row`, `Sheet`, `T`. Check the new combinations and target sizes in the rendered app. |
| 12 | `CashResult.CalculationDetails`, `i18n.tsx`, `ConsultButton`, `ConfirmedOrderAsk`, `StandaloneOrderDraft`, report and sandbox screens | Preserve `projNote` verbatim (“Results can change if real payment is late.” / “সময়মতো টাকা না এলে হিসাব বদলাতে পারে।”); consultant disclosure (“AI recommendations are informational and may be reviewed by a human consultant.”); server `result.advisory`, forecast qualification/coverage and existing report and sandbox disclosures at their corresponding surfaces. |
| 13 | `mobile/scripts/check-*.mjs`, `.github/workflows/ci.yml`, backend `test_mobile_fit.py`, `test_mobile_ask.py`, `test_mobile_business_policy.py`, `test_mobile_postgres.py`, `tests/engine/test_integration_fixtures.py` | Existing mobile tests cover mock computation, design contrast, availability, session/client storage and sandbox actions. There are no A–G screen selectors on the base branch. Existing PostgreSQL acceptance tests cover viewer denial, stale/nonauthoritative evaluation rejection and idempotent recovery. |

## Screen and route map

| Prototype | Existing route/component | Planned action | Data hook / binding |
|---|---|---|---|
| A Safe | `deals/[id]/index.tsx` and assessed state of `StandaloneOrderDraft` | Replace assessed entry. Keep draft, withheld, historical, accepted and recovery paths. | `useDeal` + `useEvaluation` or `useStandaloneOrderReview` + `useMobileEvaluation` |
| B/B′ Plan | `deals/[id]/negotiate.tsx`, `OrderFitting`, `ConfirmedOrderFit` | New shared `PlanScreen`. Keep legacy deep links and underlying proposal workflows. | `previewOrderFit` or existing mock fit hooks |
| C Risky | Unsafe assessment in `deals/[id]/index.tsx` and `StandaloneOrderDraft` | Replace assessed entry with capability-gated `NextStepGrid`. | Same evaluation hooks as A, minimum-advance result where available, `ConsultButton` |
| D Chat | `StandaloneOrderDraft` → `ConfirmedOrderAsk` | Wrap in an order-scoped route and extend the existing API binding for structured comparison. | `askConfirmedOrder`, generated `MobileAskResponse` |
| E Date sheet | `ConfirmedOrderFit` and `OrderTermsFields` | New `DateSheet` for Fit-supported dates, saving into draft state. | `previewOrderFit` with exact dates |
| F Details | Old impact tabs, standalone evaluation details, `CashResult`, `plan/pay`, consultant | Wrap preserved calculation and report features in `FinancialDetailsScreen`. | Stored evaluation and series hooks, current Fit response, versioned report checkout |
| G Review / success | `StandaloneOrderDraft` acceptance sheet, legacy `deals/[id]/approve.tsx` | New `ReviewScreen` for an explicitly bound review target. Use persisted receipt and replace back stack after success. Keep separate sandbox approval. | `useAcceptOrder`, `useRole`, server plan cash/policy/eligibility fields |

## Gaps and proposed resolution

1. **B instant amounts.** A standalone draft has no exact split for an arbitrary percentage until Fit responds. The client mock already has an engine, but sharing its amount calculation with standalone violates the no-arithmetic requirement. Agree to reveal amounts when the matching response arrives, or supply an approved engine-backed quote contract and define its latency and rounding guarantees.
2. **G unsaved draft acceptance.** Fit checks a fork without saving it. It has a source hash but no accept-ready stored evaluation ID. The current supported path is edit → save → confirm inputs → evaluate → separately review and accept. Agree to expose that path inside the redesigned journey, or provide a server-owned way to bind the reviewed exact draft to acceptance with version, role, policy, stale, retry and audit guarantees. Never call acceptance with the original evaluation ID for revised terms.
3. **B recommendation semantics.** An exact fractional minimum with display bps does not certify the same result at a whole percentage. Use a backend-certified integer recommendation, or agree to display the exact terms and treat the integer slider as a separate proposal. A 100% best-case figure is optional and must come from an explicit calculation.
4. **F single-scenario completeness.** Fit can request `include_series` via the generated contract. The handwritten request omits it. The response supplies candidate traces by scenario and comparisons of saved versus proposed, but no complete draft-aligned three-line comparison with matched without-order summary/delta on the same date horizon. Decide the server source for the without-order impact and forecast coverage. Reuse stored reports and calculation evidence with their own evaluation binding. An unsaved Fit has no reportable stored evaluation. Preserve the distinction between an existing baseline shortfall and an order-caused breach.
5. **D and role parity.** Exposed Ask v2 comparison fields can be adopted directly. The existing API accepts saved context, which the guide permits when unsaved context is unsupported. Mock order-scoped conversational parity and read-only role exploration need approved capability decisions. Hide unavailable entry points. Keep existing live role and provider provenance, and verify actual rate-limit behavior if required.
6. **G mock parity and server verification.** The mock bundle workflow is simulated and returns no standalone acceptance receipt. A demo workflow cannot establish production acceptance. Verify policy-denied, unauthorized, stale and retry cases on disposable PostgreSQL. No host Docker command was available for that run.
7. **Fixture provenance.** The existing mock engine reproduces the requested amounts, headroom and gap. Its dates differ from the illustrative HTML. The committed standalone engine integration fixtures use other orders. A synthetic standalone fixture with equivalent amounts and assessed scenarios is still required for the real app and API render checks.

## Implementation plan after the contract decisions

Add one order decision layout to own the draft, request state, scroll state and transcript. Key by authenticated session, business and order, with snapshot, input and financial revision in the draft identity. Keep the draft on in-order Back, discard it after accepted receipt or saved-term changes, and clear it with the authenticated scope. A check key covers both dates, the percentage and the input identity, plus a request sequence to reject late completions even when the user returns to the same fields.

Add the verdict entry first, then `PlanScreen` with local `PercentageControl`, `PaymentBreakdown` and `PlanResultCard` sections. Add `DateSheet`, the risky `NextStepGrid`, `FinancialDetailsScreen`, gated `ReviewScreen` with receipt, and finally `AskOrderFitScreen` in that order. Thin Expo Router files keep entry, plan, details, review and chat addressable. Reuse the existing chart, calculation, consultation, report and what-if workflows. Add only shared modules that multiple screens use. Test routing, superseded checks, the approval gate, and transcript isolation before running the viewport matrix.

## Verification passes

| Check | Pass 1 | Pass 2 |
|---|---|---|
| Install, lint and typecheck | Executed now. `npm ci`, lint, and typecheck passed. | Executed now. Lint and typecheck passed again. |
| Expo Doctor | Executed now. 19/20. Metro root check compared the C: junction path with its F: real path. | Executed now from the canonical F: directory. 20/20 passed without changing Metro config. |
| Existing mobile scripts | Executed now. 6 passed, 2 failed. Both failing mocks expected a direct SecureStore import before the current `device-store` wrapper. | Executed now. 8 passed. Updated the test harnesses to run the real wrapper with a stubbed native SecureStore. No assertions weakened. |
| Fit, policy, Ask, engine integration fixture tests | Executed now. 11 passed, 13 skipped. The PostgreSQL-backed cases were skipped. | No corresponding source changes. |
| New verification tests and selector updates | Not run. A–G implementation blocked. | Not run. |
| Expo web export | Executed now. `npx expo export --platform web` exported the current mobile app. | New screen screenshots, four-width matrix, overflow, footer, IDs and touch targets not run. |
| Prototype values | Executed now against existing mock order-fitting engine (`check-order-fitting.mjs` fixture input with no financing or actions). 34% gives ৳1,02,000 upfront, ৳1,98,000 remaining, safe, and ৳2,000 above reserve. 40% gives ৳1,20,000, ৳1,80,000, safe, and ৳20,000 above reserve. 0% gives ৳1,00,000 gap. | Standalone fixture and on-screen copy/figures not run. |
| AppQuest tracker | Executed now. `python scripts/tasks.py check` passed. | No workflow acceptance status changed. |
| Reference calculator | Executed now. `reference_engine.py --check` passed 22 cases and `selftest.py` reported zero failures. | No calculator source changes. |

## Acceptance checklist (§15)

| Acceptance item | Status and evidence |
|---|---|
| Saved verdict routes to A/B/C | Unverified. Current route still opens the prior detail screens. |
| No internal IDs on A–G | Unverified. A–G unavailable to render. |
| B one-scroll hierarchy | Unverified. B unavailable. |
| Slider, stepper, typing and reset share value | Unverified. B unavailable. Whole-percent recommendation contract pending. |
| Immediate amounts, immediate Checking, no stale results | Blocked. Standalone Fit returns amounts with the asynchronous result. New stale guard unimplemented. |
| 34%, 40% and original-gap screenshot values | Mock engine passed. App display and standalone blocked/unverified. |
| Save dates checks, Cancel preserves | Unverified. Fit supports dates. E unavailable. |
| B navigation round-trips preserve draft | Unverified. New layout unavailable. |
| Order-scoped chat, no apply, disclosure and provenance | Unverified. Existing Ask uses saved context and provenance. New transcript and chat screen unavailable. |
| F hierarchy and one active scenario | Unverified. F unavailable. Draft-aligned comparison contract pending. |
| F hero, conditional date and comparison statuses | Unverified. Existing engine fields identified. |
| F real chart, shading, gestures and keyboard | Unverified. Fit/stored series identified. Render and interaction checks pending. |
| F scenario explanations and exact reconciliation | Unverified. Explanation sheet unavailable. |
| F calculation, report, consultant and disclosures | Unverified. Existing facilities mapped. Unsaved report binding unavailable. |
| G three-check gate and reasons | Unverified. Engine and membership signals identified. G unavailable. |
| G reviewed version, real success and Back after success | Blocked for unsaved plans. Existing acceptance requires a current stored evaluation. |
| C no approve and no universal promise | Unverified. C unavailable. |
| C next-step grid, draft context and capability reflow | Unverified. Grid unavailable. |
| Server rejects unauthorized and policy-violating acceptance | Source inspected for saved acceptance. Runtime unverified. See gaps 2 and 6. |
| Design tokens | Unverified on A–G. Base contrast tests passed. |
| Light-only design | Unverified on A–G. |
| 320/375/390/430 px, overflow and footer | Unverified. Baseline export passed. |
| 44 px touch targets, contrast and labels | Unverified on A–G. |
| Reduced motion | Unverified. |
| Inspection and gaps recorded | Pass. See inspection table and gaps above. |
| Existing tests and new coverage | Existing mobile scripts pass after harness repairs. New tests blocked with the screen implementation. |
