# OrderFit mobile prototype integration

The initial inspection started from `origin/main` at `9694fe21` and imported the three prototype sources from `origin/UX-Prototype` at `5d9b4662`. The implementation fast-forwarded to `094db26a` before rebuilding the assessed flow in `mobile/`. The initial inspection and the subsequent implementation results are recorded below.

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

This table records the initial contract inspection. The rebuild verification table below has the current status.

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

## Rebuild using the existing API

The user approved two adaptations. Payment amounts appear when the matching Fit response arrives. Revised terms first go through the existing versioned order edit, input confirmation and evaluation commands. G binds to the resulting stored evaluation ID, and success appears after the acceptance receipt. The backend and web client were outside this rebuild. The legacy workflow remains reachable from details and handles drafts, withheld or stale inputs, saved bundles, accepted orders and payment history. Mock mode uses its existing engine, fitted-plan flow and sandbox review. The new Ask and payment-date controls are gated by the capabilities available in each mode.

`deals/[id]/index.tsx` selects A/B/C from the saved engine verdict. `decision.tsx` opens B′/D/F/G and success. E uses the shared sheet shell. The nested order layout holds drafts, pending terms and chat transcripts, keyed by session, business and order. The draft key also binds the evaluation, input and financial revisions, percentage or exact amount, and both dates. Fit defaults a missing advance date on the server. The screen retains state while navigating within the order. Leaving that order's stack discards the draft and chat, and logout or business changes clear their scope. The existing order command store owns resumable saved edits and evaluations.

## Rebuild verification passes

| Pass | Executed now and result |
|---|---|
| 1 — compilation and web | TypeScript caught shared component prop mismatches, and lint flagged responder refs and JSX punctuation. Fixed both. Expo Doctor detected SDK patch drift. Applied the SDK 58-compatible versions with `expo install --fix`. Initial mock browser B exposed the old direct SecureStore dependency on web. Switched mock policy storage to the same device adapter already used by authenticated flows. |
| 2 — API and initial rendering | 25 backend tests passed against a disposable local PostgreSQL 16 cluster with the production migrations, runtime role and existing test cases. The temporary runner substituted that cluster for the Docker fixture. The first standalone parity seed placed supplier cost before the Downside receipt date. Moving the synthetic cost after the forecast advance reproduced the required figures. The existing engine and its timing logic were used as shipped. |
| 3 — regression and acceptance | Lint, typecheck, Expo Doctor 20/20 and all nine mobile scripts passed. Both mock and standalone web exports passed. Chromium captured all seven A–G screens at 320, 375, 390 and 430 px. Mock B and F passed at 390 px. The standalone browser journey changed the payment date, kept the draft and chat through Back, saved terms, confirmed inputs, reevaluated, accepted the new evaluation ID and returned to Orders. The server rejected a cash-safe 40% advance under 30% policy with HTTP 409. Existing backend tests also exercised viewer denial, stale evaluation rejection and acceptance replay. |
| AppQuest tracker | `python scripts/tasks.py check` passed. FE-08 still requires the full phone journey. No task status was advanced. |

### Current §15 acceptance status

| Acceptance item | Status and evidence |
|---|---|
| A/B/C routes follow engine verdicts | Pass. Live browser opened the safe, adjust and unsafe seed orders. Both live and mock status mappings are covered by the decision script. |
| No internal IDs on A–G | Pass. Browser checked seeded order and evaluation IDs against rendered text at all four widths. |
| B one-scroll order and primary action | Pass. Inspected native component hierarchy and Chromium renders. The approved primary action is Save and reevaluate. |
| Slider, stepper, typed value and reset | Partial. Shared state, labels and result keys are wired. Typed values were exercised in Chromium. Native drag and screen-reader gestures remain unverified. |
| Amounts, Checking and superseded results | Pass for the approved async behavior. Chromium observed Checking, then exact engine amounts. A test delivers an old result after the current one and verifies it is ignored. |
| 34%, 40% and original gap | Pass. Both engines returned the target figures. Chromium verified ৳1,02,000 / ৳1,98,000 and ৳2,000 above reserve at 34%, ৳1,20,000 / ৳1,80,000 and ৳20,000 at 40%, and original gap ৳1,00,000. The live engine's exact minimum is represented separately from an integer slider choice. |
| E Save and Cancel | Pass in standalone Chromium. Save made a new Fit request with the selected date. Cancel preserved the draft. Mock mode lacks the same payment-date contract. |
| B → D/F/E → B | Pass in standalone Chromium. Percentage, dates or current keyed result remained available. |
| Chat order scope, advisory, provenance | Pass for standalone template mode and per-order key tests. Browser submitted a question and recovered the conversation after Back. Live provider and assistive technology were not exercised. |
| F hierarchy and active scenario | Pass for the implemented scope. Comparison precedes chart. Active figures come from one evaluation or Fit response. Without-order summary is shown for an adjusted draft only when the forecast horizons match. |
| F signed hero, date and comparison status | Partial. Engine figures and comparison statuses are bound. Fit's first-shortfall field represents an order-caused shortfall; a separate inherited reserve date is unavailable in that response. |
| F forecast chart | Partial. Engine forecast, reserve shading, lowest marker and keyboard readout exercised in Chromium. Horizontal drag and vertical scroll interaction on device remain unverified. |
| F explanation and reconciliation | Partial. Active-scenario values and plain language are shown. The engine contract supplies no gap components for an itemized money split. |
| F calculation, report, consultant, disclosure | Partial. Existing routes and verbatim disclosures are wired. PDF is scoped to the saved evaluation. Paid PDF generation and consultant submission were not exercised. |
| G three independent checks | Pass. The existing server cash, policy and role data feed the three checks, with eight combinations covered by test. The server rejected a cash-safe, policy-denied acceptance. |
| G reviewed version, success and Back | Pass for the tested browser journey. Request and receipt used the same new evaluation ID, which differed from the original. Review was replaced by success, and Back to orders returned to the list. Native hardware Back after success remains unverified. |
| C never has Confirm and does not promise a solution | Pass in Chromium. Engine-proven infeasibility controls the no-solution copy. |
| C next steps | Partial. Capability-gated, full-surface cards and non-approval action tested in layout. Exact prototype icon treatment and every capability combination remain unverified. |
| Server unauthorized and policy denial | Pass on disposable local PostgreSQL. Viewer and policy-only denial exercised. Hosted enforcement was not exercised. |
| Token mapping | Pass for light app tokens and the 64 existing contrast pairs. Full visual parity was not audited. |
| Light mode | Pass in source. The new flow supplies the app's light palette locally. |
| Widths, overflow and footer | Pass in Chromium at 320, 375, 390 and 430 px. A–G captures plus one success capture and two mock captures. Browser checked scroller width and footer geometry. |
| Targets, contrast, screen reader | Partial. Key target sizes were measured at 44 px or larger. Native screen-reader announcement, focus transfer, 130% font scaling and a full target census remain unverified. |
| Reduced motion | Partial. Browser matrix ran with reduced motion enabled, and the nested stack and modal use the existing preference. Native animations remain unverified. |
| Inspection and contract gaps | Pass. Initial table and remaining behavior differences are recorded here. |
| Tests | Pass. Eight existing scripts, one new decision test script and 25 targeted backend tests passed. There were no existing A–G screen selectors to change. |

The new prototype copy is English. The existing workflow, disclosures and engine reply language retain the app's locale behavior. Remaining contract differences include the missing engine-provided without-order impact delta for live mode, reports for unsaved plans, and parity for mock chat. Native iOS and Android, hosted acceptance and external provider actions were not run.

## Pre-push recheck

- Mobile lint and typecheck passed. Expo Doctor passed 20 of 20 checks and all nine mobile scripts passed. Expo exported iOS, Android and web bundles in both mock and standalone modes. Android platform-tools and an iOS runtime were unavailable on the verification host, so the exports establish bundling only.
- Chromium rechecked A–G at 320, 375, 390 and 430 px and mock B and F at 390 px. A delayed response from the real Fit API arrived after a newer response and left the current 40% result intact. Typing, stepper buttons, keyboard adjustment, reset, chat isolation and rejection of a mismatched reviewed evaluation passed.
- Touch emulation initially left the slider at its starting value. The shared horizontal scrub handler now uses web pointer events and allows vertical panning. Slider dragging, horizontal chart readout and vertical scrolling over the chart passed in Chromium touch emulation.
- The standalone browser journey and exact-value fixture passed again. The acceptance command referenced the new stored evaluation, and the server again rejected the cash-safe 40% plan under a 30% policy cap.
- The backend test suite reported 804 passed and 89 skipped without Docker. A separate run of the 25 targeted tests against disposable PostgreSQL passed. Backend Ruff still reports the existing Applink findings already present on `main` at `094db26a`. The mobile rebuild does not change the affected backend files. [Baseline GitHub Actions run](https://github.com/httprity/orderfit_appquest/actions/runs/48368949541)
- Native hardware Back, screen-reader focus, hosted acceptance, paid PDF delivery and external providers remain unverified.

## Frontend-only alignment pass (backend dependencies)

This pass changed only `mobile/` code. It did not change backend files, the financial engine, API contracts, generated types, database migrations, authentication or permissions. The items below can't be finished on the frontend without making up a figure or a permission, so they stay open until the backend provides them.

| # | Needed from the backend | Why the frontend can't fill it in | What the app does now |
|---|---|---|---|
| 1 | Remaining share in basis points (`remaining_bps`) on `PlanFiguresResponse` | Calculating it as 100% minus the upfront percentage would be app-side money maths, and it isn't exact when the upfront amount is a fixed sum | The demo shows the engine's per-line share. In live mode the remaining percentage is left out; the amount and date still show |
| 2 | Lowest-cash impact (with versus without this order), for the same plan and the same dates | Subtracting two balances in the app would fabricate an engine output | The "Impact on your lowest cash balance" strip is hidden in both modes |
| 3 | Without-order forecast that covers the same dates as an unsaved plan | The saved without-order figure may cover different dates from the plan being explored | "Without this order" is shown only when the engine supplied it for the same scenario |
| 4 | A checked whole-percent recommendation | The engine's minimum can be fractional or only a lower bound. Rounding it in the app isn't certified | "Recommended" appears only when the minimum is within policy, proven, exact, final and has `advance_bps`. Otherwise the app shows the reason and uses the current terms |
| 5 | A way to read the acceptance receipt (for example `GET /orders/{id}/acceptance`) | Accepting clears `live_evaluation_id`, and `mobile.order_acceptance` has no read endpoint | Live success reads the accepted order and the evaluation ID from the accept response. It shows the terms only when the order status is `accepted` and the evaluation belongs to that order. Otherwise it sends the user back to the order |
| 6 | Accepting an unsaved, reviewed plan (gap 2 above) | Confirming with the original evaluation ID for changed terms isn't allowed | With live data, the plan button stays "Save and reevaluate" and goes through the existing order workflow |
| 7 | Read-only plan exploration for Viewer and Auditor (gap 5 above) | Fit preview and Ask refuse these roles on the server | The demo lets every role explore; Review blocks confirmation. Live mode hides plan editing and Ask for those roles |
| 8 | Demo engine that takes payment dates into account | The mock calculator ignores dates, and changing it isn't a contract decision for this pass | The demo opens the dates sheet. If the dates change, the plan says "New dates need a fresh check." and Review stays off until "Use original dates" |
| 9 | Paid report purchase in live mode | `reportPurchase` is off in live availability | The "Download report" card appears only where the feature is available, in both modes |
| 10 | Bangla for engine notices and Ask answers | Notice and answer text comes from the server | Engine messages are shown as sent. Only the app's own wording on the decision screens is translated |

### Resolved in the app this pass

- The remaining percentage, the lowest-cash marker and the comparison wording now use engine-reported values only. App-side subtraction was removed.
- Engine notices (`notices`, `messages`, a shortfall that exists without the order, forecast coverage) now appear on the order, plan and details screens.
- A `withheld`, `qualified` or `none` verdict, or a response with no result, no longer shows as "This plan works". It shows the engine's reason instead.
- The live success screen no longer depends on in-memory state.
- The report card is controlled by data-mode availability instead of being always on.
- Ask's context line says which saved terms the answers use. The live "Falls below reserve" colour now follows `first_shortfall_date` and `reserve_protected`, not the label text.
- The text on the redesigned decision screens now switches between Bangla and English (`mobile/src/lib/decision-text.ts`). The demo Ask parser also accepts Bangla digits and wording.
- Light and dark modes: the redesigned screens used to force the prototype's light palette. In dark mode that showed white order cards on Home and the Orders list, and the decision screens stayed light. `kit.tsx` now has a light palette (the prototype values) and a dark palette built from the app's dark theme tokens. `useD()` picks the one for the current theme, `LightSurface` was removed from the decision flow, and the chart, slider, overlay and button colours that were hard-coded now come from the palette. Main dark text and state pairs measure 5.2:1 or higher.

## Live integration pass (frontend only, tested against the local API)

This pass again changed only `mobile/` code and this file. It was tested against the real mobile API on a disposable local PostgreSQL database with synthetic businesses, using the runtime database role.

### Changed on the frontend

- **Cold start and reload.** `app/_layout.tsx` cleared the query cache on every session restore, which froze saved sessions and broke direct order links. The cache is now cleared only when the signed-in user or business changes.
- **Recommendation (table item 4, now resolved).** "Recommended" uses the engine's exact `advance_minor` and `within_policy_display_bps`, so fractional minimums (13.34%) are shown and saved as the exact amount, with no rounding and no `advance_bps` requirement. It still appears only when the minimum is within policy, proven, final and matches the minimum plan.
- **Saving a changed plan (table item 6, now resolved with existing endpoints).** "Save and review plan" runs save terms → input review → confirm inputs → evaluate → the redesigned Review, inside the decision flow (`components/decision/SavePlan.tsx`). Each write uses the durable idempotent command store. It stops if the order was accepted or the financial revision changed, stops on blocking findings, asks the user to acknowledge warnings (tied to the snapshot hash), and only reaches Review with the fresh evaluation ID. Acceptance still needs the user to tap Accept.
- **Wording and data.** Zero upfront shows 0%. Policy-only problems are worded as policy, not as a cash shortage. Known engine codes have English and Bangla text; unknown messages are shown as sent. Live lists show the API customer name and `public_ref`, and no verdict chip when the API gives none. Stale, ineligible and already-accepted errors have specific messages.
- **Existing shortfall.** An order the engine marks `existing_shortfall` and `eligible_to_accept` was blocked by the app. It now shows "This order passes the cash check" and can be accepted.
- **Ask.** A `review` result showed as "Risky". It now shows "Needs review".
- **Bangla.** Redesigned screens use Bangla digits in Bangla mode, the chart axis is localized, "Forecast as of" is fixed, and a minus sign can no longer wrap away from its amount.

### Investigated, not a backend defect

- **Intermittent `422 INVALID_INPUT` on confirm.** `POST …/confirm` with `snapshot_hash: null` returns 422. The review returns a null hash when there is a blocking finding or opening cash or reserve policy is missing (`services/orders.py:437-469`). The earlier probe sent it unchecked. The app never confirms with a null hash.

### Still needs the backend (unchanged)

Table items 1, 2, 3, 5, 7, 9 and 10 above, and item 8 for the demo. Also: an order-list verdict field for orders whose live evaluation is not current, and engine-side Bangla text for messages the app has no code for.
