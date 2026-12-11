# Implementation guide: OrderFit financial decision experience

**Audience:** the coding agent (and Tayeb) implementing this redesign inside the real OrderFit application.
**Companion files:** `orderfit-ux-prototype.html` (interaction source of truth) and `DESIGN-SPEC.md` (visual source of truth).

---

## 0. Ground rules

1. **The HTML prototype is the source of truth for layout, copy and interaction.** Reproduce it with the application's own components, navigation, state management and styling system.
2. **Do not ship the prototype.** Do not embed it in a WebView, iframe or HTML screen, and don't copy its DOM or CSS wholesale. Rebuild it with the app's own components.
3. **Do not copy the prototype's financial data or logic.** The `DEMO` object and the functions that read it (`resolveNow`, `fx`, the fixture tables, the chat `answer()` rules and the chart series) are demonstration scaffolding. Every financial value in production comes from the existing OrderFit financial engine and APIs.
   - The only arithmetic in the prototype is the payment split (`order value × percentage`). Even that should come from the engine or API output if one exists, so rounding rules match.
4. **Do not change financial meaning.** Do not change the engine, its formulas, the verdict rules or the API contracts to fit this UI. If the UI needs a value the engine doesn't produce, stop and raise it. Don't derive it in the client.
5. **Preserve existing functionality.** Nothing in §3 may be removed or made unreachable.
6. **This guide invents no API endpoints, file paths or backend contracts.** Wherever it says *INSPECT*, find the real one in the codebase and use it. If it doesn't exist, report the gap instead of inventing it.

---

## 1. What to inspect before writing code

Record what you find (file, component, endpoint and field names) in your implementation notes before changing anything.

| # | INSPECT | Why |
|---|---|---|
| 1 | Repository instructions (`AGENTS.md` files at the root and in the app directory you change). The root file describes a React Native (Expo) mobile app with its own API, alongside the Next.js web app. Confirm which client(s) this redesign targets. | Scope, conventions and task tracking |
| 2 | Current routes/screens for: order list or latest verdicts, order detail or **Order impact**, **Payment terms**, what-if or assistant chat, financial details or full calculation, decision report (PDF), approval or confirmation, consultant support | You will merge or replace screens. Know every entry point and deep link |
| 3 | The engine/API contract for an **assessment**: lowest projected cash, minimum reserve, funding gap or safety margin, first day below reserve, verdict enum, cash-flow series (with and without the order, original and adjusted), and calculation or report references | Every number on A, B, C, F, G binds to these |
| 4 | The contract for **reassessing a revised payment plan** (upfront %, payment dates): request shape, response shape, units (percent vs basis points vs fraction), rounding, versioning or stale-input token, idempotency, latency, error types | Drives the slider/result loop (§6) |
| 5 | How the engine produces a **recommended upfront percentage**, and how it reports that **no feasible plan exists** | Section 3 of B, and screen C |
| 6 | **Business policy** data: where an advance-payment limit (e.g. "max 30% upfront") lives, who sets it, and whether the server enforces it on approval | §8 |
| 7 | **Permission model**: which role or permission may approve or confirm an order, how the client learns it, and whether the server rejects unauthorised approvals | §9 |
| 8 | The existing **approval/confirmation action**: its exact name in the product ("Confirm order", "Approve", "Accept offer", "Record decision", …), its request, what evidence it records, and that it is sandbox-only under the current plan | Screen G |
| 9 | The **AI assistant integration**: how order context is passed, the provenance field (live AI vs template fallback), supported question types, the missing-information and unsupported responses, and rate limits | §10 |
| 10 | State management and caching (store, query cache, navigation params), and how caches clear on logout or business change | §11 |
| 11 | Theme tokens: brand orange, font family, spacing and radii, and existing button, list-row and sheet components | Map `DESIGN-SPEC.md` placeholders to real tokens |
| 12 | Mandatory financial disclosures and their current text and placement | Must be kept verbatim (§3) |
| 13 | Existing tests (unit, integration, e2e) for these screens | Keep them meaningful. Update selectors, don't weaken assertions |

---

## 2. Scope of permitted changes

**In scope**
- Presentation-layer components, screens, navigation and client state for the financial decision flow (screens A–G and the entry list behaviour).
- Mapping design tokens into the existing theme (new tokens only where none exist, named to match the existing system).
- Client-side wiring to **existing** engine, assessment, policy, permission, assistant and approval APIs.
- Copy changes listed in `DESIGN-SPEC.md` §13 (subject to any localisation system the app uses).
- Tests for the new behaviour.

**Out of scope without separate approval**
- Changing the financial engine, its formulas, verdict thresholds or response semantics.
- New backend endpoints, database changes or contract changes. If one is needed, write it up as a proposal and stop.
- Real AI provider changes, real payment, bank, email or lender integrations (execution stays sandbox-only).
- Redesigning the Home screen or Orders dashboard beyond what's needed to open these detail screens.
- Removing or hiding any feature listed in §3.

---

## 3. Existing functionality that must be preserved

- **The financial verdict and every figure** the current Order impact and Payment terms screens show. They move to the new layout or to Financial details (F). They are not deleted.
- **Lowest projected cash, minimum reserve, funding gap or safety margin, first day below reserve.** These are on F and are no longer repeated on B's first section.
- **Original vs adjusted cash-flow comparison, and the without-order comparison** (F).
- **Full calculation access** (F → existing full-calculation screen).
- **Decision report PDF** (F → existing report generation or download).
- **Consultant support** (F, C footer, chat unsupported-answer chip).
- **What-if / assistant capability** (D, launched from the Ask OrderFit badge).
- **Payment date editing**, with every date the engine supports (E).
- **Financing or other options**, where the app supports them ("Explore other options" on B and C).
- **Human approval, audit evidence, stale-input rejection, tenant isolation.** These are system invariants and must not be bypassed by the new flow.
- **Mandatory disclosures**, verbatim. The prototype's disclosure text is a placeholder.

---

## 4. Navigation

```
Order list ─┬─ safe ───────▶ A ─┬─ Confirm order ─────────────▶ G (saved terms)
            │                   ├─ Edit payment terms ────────▶ B′ ─▶ G (draft)
            │                   └─ See financial details ─────▶ F
            ├─ needs changes ▶ B ─┬─ Review payment plan ─────▶ G (draft) ─▶ G✓
            │                     ├─ Ask OrderFit badge ──────▶ D
            │                     ├─ Edit payment dates ──────▶ E (sheet over B)
            │                     └─ See financial details ───▶ F
            └─ risky ────────▶ C ─┬─ Ask OrderFit ────────────▶ D
                                  ├─ Try different terms ─────▶ B′
                                  └─ See financial details ───▶ F
```

- Route on the **engine verdict** of the saved order: safe → A, needs changes → B, risky → C. Do not route on client-side thresholds.
- B and B′ are **one screen component** with two modes:
  - `full` (needs-changes order): shows the problem section, the heading "Make it work" and the recommended baseline.
  - `edit` (from A or C): no problem section, the heading "Payment terms", and the current terms as the baseline.
- G shows one of two plans:
  - the **saved terms** (from A's Confirm order), or
  - the **draft plan** (from B/B′).
  These must be explicit. Never review a draft the user didn't build on that screen.
- After a successful confirmation, replace the stack so Back cannot return to G. In the prototype the stack becomes `[list, success]`.
- System or hardware back follows the same rules as the header back button.

---

## 5. Screen-by-screen requirements

Copy is exact. See `DESIGN-SPEC.md` §13.

### Entry: Latest order verdicts (prototype only)
This list exists only to open the three demo orders. Do not redesign the app's real Home or Orders screens. Make sure the existing list opens the right detail screen (§4) and shows a verdict chip consistent with the engine verdict.

### A — Safe order
- Header: back, title "Order details", subtitle **customer name**. Never the internal order ID.
- Green assessment: "You're good to go." / copy / **Cash above your reserve** = engine safety margin (lowest projected cash minus reserve, *as returned by the engine*).
- 2 × 2 bento: Order value · Delivery · Upfront payment (amount, % · by date) · Remaining payment (amount, % · by date). The values are the **saved** terms.
- Footer: one primary button. **Confirm order** in the prototype. Use the product's existing approval wording (INSPECT §1-8) and update the copy in both places.
- Rows: Edit payment terms → B′, See financial details → F.
- If a draft exists for this order, show the "You have unsaved payment changes…" note with *Continue editing*.
- Don't push safe orders through the adjustment flow.

### B — Accept with changes (the key screen)
One continuous scrolling screen. Do not split it into steps or tabs.
1. **Identity:** customer name (24/700), order value (20/700), delivery date. The header is just back plus "Order details".
2. **Problem** (soft orange): "Almost good to go." / copy / **Extra cash you need** = engine funding gap for the *saved* terms. Do not repeat lowest cash or reserve here.
3. **Solution:** "Make it work" plus the **Ask OrderFit** badge (small, tappable, opens D). Lead: "Get some money upfront".
4. **Percentage control** (always visible, never collapsed):
   - The big editable percentage, ± steppers and the 0–100 slider.
   - A recommended marker, shown when the thumb has moved away from it.
   - The status tag "Recommended" or "Your choice", plus *Reset to recommended*.
   - The recommended value and any custom value use **the same control**. The initial value is the engine's recommended percentage.
5. **Payments:** upfront and remaining amounts and dates, side by side, plus the *Edit payment dates* link. These update **on every change**, before the reassessment returns.
6. **Result:** directly under the controls. States: Checking / This plan works / This plan still needs changes / Failure (§6).
   - Policy note under it when a limit exists (§8).
7. **Primary:** "Review payment plan". Disabled unless the current inputs have a completed result.
   - Rows below the content: See financial details · Explore other options (only where supported; otherwise remove the row rather than showing a dead control).

### C — Unsafe order
- Red assessment: "This order is risky." / copy / **Extra cash you need** = engine funding gap.
- If the engine reports that no feasible plan exists, show the no-solution block. The "even if paid everything upfront" sentence must use an **engine-provided** best-case value. If the engine doesn't provide one, use a generic sentence instead ("We couldn't find payment terms that make this order safe.").
- Order summary bento, then the **"What you can do" next-step grid**. Exact layout and tokens are in `DESIGN-SPEC.md` §6.5a. Build it as a two-column grid with a 10 px gap:
  1. **Ask OrderFit** (full width, warm tint, sparkle icon, up-right arrow): opens the **existing** order-scoped assistant (D) for this order, with its context loaded. It must not start a new or different AI flow.
  2. **Change payment terms** (left) opens B′ in edit mode. **Other options** (right) opens the existing alternatives or financing flow where the app supports it. Both cards are equal width and equal height.
  3. **See financial details** (full-width quiet link, chart icon and chevron) opens F. It must not look like a card.
- Every card is a single pressable element covering its whole surface: one accessible name made of the heading plus the supporting text, and a pressed-state background. No other animation.
- Navigation from these cards keeps the order context and any unsaved draft for this order (§11). The same draft is used whether B′ is reached from here or elsewhere.
- **Capability gating:** render only the options this order and app support (INSPECT §1-2/§1-9).
  - If one row-2 option is missing, the remaining card spans both columns.
  - If both are missing, drop row 2.
  - If the assistant is unavailable, drop row 1.
  - Never render a disabled or dead card.
  - In the prototype, "Other options" is a demo-only toast.
- Don't add actions, figures, badges or longer descriptions to this section.
- Footer: secondary **Talk to a consultant**. **No Confirm, Approve or Accept action** on this screen.
- Never suggest that every risky order can be fixed.

### D — Ask OrderFit
See §10.

### E — Payment dates (bottom sheet)
- The fields are the payment dates the engine supports (the prototype shows upfront and remaining). If the engine supports more instalments, extend the list rather than hiding them.
- Validation is client-side for obvious errors only (missing date, remaining before upfront). The server stays authoritative.
- **Save dates:** update the draft and trigger reassessment (§6).
- **Cancel**, a scrim tap or Escape: discard edits and keep the previous values.
- Upfront date disabled when the upfront percentage is 0.

### F — Financial details
Layout, tokens and copy: `DESIGN-SPEC.md` §6.15, §6.15a and §13. Keep the order exactly: plan row → overview bento → comparison → chart → "Understand your finances" → consultant row → disclaimer. The comparison must come before the chart.

**Scenario binding.** Every figure on F belongs to one **active scenario**: the order's current draft (percentage plus dates) if it has a completed reassessment, otherwise its saved terms.
- Never mix figures from different scenarios on one screen.
- Never hard-code a specific order's values into reusable components.
- If the draft is mid-check or the check failed, the hero shows the not-checked or failure state and the scenario-dependent values show "—". Don't fall back silently to old numbers.
- Re-render when a pending check for this order resolves while F is open.

**Plan row.** "Your current payment plan" when the draft equals the saved terms. Otherwise "Your adjusted payment plan" with "Not saved · saved terms are X% upfront". Pill "{pct}% upfront" bound to the draft.

**Overview bento.**
- **Hero:**
  - When the engine reports the lowest balance below the reserve: "Extra money you need" = the engine **funding gap**, coloured by the engine verdict (risk red, adjust orange).
  - When at or above the reserve: "Cash above your reserve" = the engine **safety margin** (green).
  - Never show a funding-gap warning for a safe scenario.
- **Cards:** "Lowest cash balance" = engine lowest projected cash. "Minimum cash to keep" = the engine/business **minimum reserve**.
- **Date card:** only when the engine returns a first-below-reserve date.

**Comparison.**
- "Without this order" = engine without-order lowest cash.
- "With this order" = the active scenario's lowest cash.
- Each status ("Enough cash" / "Not enough cash") comes from **that scenario's own engine assessment**: falls below the reserve or not. Don't decide it by card position or by a client threshold.
- "Impact on your lowest cash balance" = with-order lowest minus without-order lowest. Use the engine's own delta if it provides one; otherwise show the display difference of the two engine values. Label it only as an impact on the lowest balance. **Never** call it a loss, profit reduction or order cost.

**Keep these metrics distinct.** They are not interchangeable:

| Metric | Meaning | Where |
|---|---|---|
| Negative cash balance | Lowest projected cash below zero | Lowest cash balance (red value) |
| Reserve shortfall | How far the lowest balance falls below the reserve | Hero (as funding gap) |
| Funding gap | Extra money needed to stay at the reserve, as the engine defines it | Hero "Extra money you need" |
| Cash above reserve | Safety margin when at or above the reserve | Hero (safe) |
| Impact of accepting | With-order lowest minus without-order lowest | Impact strip |

**Chart — "How your cash changes".**
- **Replace every illustrative chart point with the engine-generated cash-flow forecast.** The prototype's `chart.without` / `chart.plans` arrays are synthetic shapes whose only true points are the lowest values. Do not ship them, interpolate between them, or derive a line for an unchecked percentage. Do not invent forecasting logic.
- **Lines:**
  - Without this order (neutral grey, solid).
  - With this order (active scenario, 3 px solid, green when safe, red when risky, orange when adjust).
  - Saved terms (dashed, only when the plan is adjusted and the engine returns that series).
  - Minimum to keep (dashed, labelled).
  - Colour comes from the engine assessment of each scenario. Line style and labels make it readable without colour.
- **Shortfall shading:** only where the active scenario's real series is below the reserve. Highlight the real lowest point.
- **Interaction:** tap, drag or hover snaps to the nearest forecast point and shows its date and balances in the readout above the chart. Arrow keys do the same. Keep vertical page scrolling working: in React Native, use a horizontal-only pan responder or gesture handler, the equivalent of `touch-action: pan-y`.
- Remove the prototype disclosure ("Illustrative forecast · Prototype data" and its info text) once real data is bound. Keep any disclosure the existing app requires for forecasts.
- If the engine has no series for the active scenario, say so plainly. Never draw a placeholder line.

**Understand your finances.**
- "What do these numbers mean?" opens the explanation sheet.
- "Full calculation" opens the **existing** full-calculation screen.
- "Download report" triggers the **existing** decision-report PDF.
- "Need some help? / Talk to a consultant" opens the **existing** consultant support. No new consultant workflow.
- Hide any card whose capability doesn't exist (the next-step grid's reflow rules apply).

**Explanation sheet — "Let's understand your numbers".**
- Three expandable rows (Lowest cash balance, Minimum cash to keep, then Extra money you need or Cash above your reserve), each with the scenario's actual amount and one plain sentence (`DESIGN-SPEC.md` §6.15a).
- Generate the sentences from engine values and the engine's definitions.
- Only show the "get back to ৳0 + keep your minimum cash" split when the engine's figures reconcile exactly (`|lowest| + reserve = gap`). The engine's gap definition may include other components (buffers, fees, timing), so never assume the split.
- If the engine exposes its own gap components, prefer those.

**Disclaimer:** the existing mandatory text, verbatim.

### G — Review payment plan
- Header: back plus "Review" and the customer name. Title "Review payment plan".
- Upfront % (large), upfront amount and date, remaining amount and date, the result surface, and **three separate checks**:
  1. **Cash safety:** engine verdict for exactly these inputs.
  2. **Business policy:** server-provided policy evaluation.
  3. **Your permission:** server-provided capability.
- **Confirm order** (or the existing approval wording) is rendered **only when all three pass**.
  - Otherwise show the blocked note with every applicable reason, plus "Change payment plan" (cash or policy problems) or "Back to plan" (permission only).
  - Never show an enabled approval button to someone who can't approve.
- On confirm: call the existing approval action, which must carry the **inputs version or assessment ID** that was reviewed, so the server can reject stale input. Show the success state only after the server confirms. On failure, stay on G with an error, and don't show success.

---

## 6. Financial reassessment behaviour

The prototype simulates this with a 450 ms debounce and fixtures. Production:

1. **Any change to percentage or dates** creates a new draft input set. At once:
   - Update the payment amounts (display only).
   - Put the result into **Checking** (`aria-busy`) and hide the previous result.
   - Disable "Review payment plan".
2. **Debounce** slider drags (around 300–500 ms after the last change, or on release). Steppers, typed values and saved dates can request immediately.
3. **Cancel or ignore superseded requests.** Tag each request with the input set it was made for. When a response arrives, apply it only if it matches the **current** inputs. The prototype does this with `checkKey`.
4. **Never show a stale result.** A result belongs to exactly one input set (percentage plus dates plus any version token).
5. **Failure** (timeout, network, 5xx): show "We couldn't check this plan." with *Try again*. A technical failure is **not** a financial rejection. Don't show red or "risky" for it.
6. Units and rounding come from the contract (INSPECT §1-4). If the API uses fractions or basis points, convert at the edge and keep integer percentages in the UI only if the contract allows them.
7. Keep the review's result tied to the same assessment ID or version. If the inputs changed since, G must reassess or block.

---

## 7. Data binding

Every value comes from the real application. Never from the prototype's `DEMO` object.

| UI value | Prototype source (demo only) | Production binding |
|---|---|---|
| Customer name | `DEMO.orders[id].customer` | Order record (INSPECT) |
| Order value, delivery date | `value`, `delivery` | Order record |
| Saved upfront %, saved payment dates | `terms` | Saved order terms |
| Verdict / routing | `verdict` | Engine assessment verdict enum |
| Extra cash you need (B/C) | `assessment.gap` / fixture | Engine funding gap for saved terms |
| Cash above your reserve (A) | fixture `vsReserve` | Engine safety margin |
| Recommended upfront % | `recommendedPct` | Engine recommendation (INSPECT §1-5) |
| No feasible plan, best case | `recommendedPct: null`, fixture 100 | Engine feasibility output |
| Upfront / remaining amounts | `order value × %` (arithmetic) | Engine/API amounts if provided; otherwise the documented rounding rule |
| Plan result (safe, margin, gap) | `fixtures[pct]` | Reassessment response |
| Lowest cash, reserve, first day below | fixtures | Assessment / reassessment response for the active scenario |
| F hero: funding gap / safety margin | fixture `vsReserve` | Engine funding gap or safety margin (not recomputed in the client) |
| F comparison status (enough / not enough cash) | `withoutOrder.belowReserve`, fixture `firstBelow` | Engine assessment of each scenario |
| F impact on lowest cash | display difference of two fixture values | Engine delta if available, else difference of the two engine values |
| F explanation sentences and split | generated from fixtures, split only when values reconcile | Generated from engine values and definitions, or engine-provided components |
| Without-order lowest cash | `withoutOrder` | Engine comparison output |
| Cash-flow chart lines | `chart.without`, `chart.plans[pct]` (synthetic) | Engine cash-flow forecast series per scenario (**required**: replace all illustrative points) |
| Business policy limit | `DEMO.policy.maxUpfrontPct` | Policy settings + server evaluation |
| Can approve | dev toggle | Server-provided permission |
| Chat answers and provenance | `answer()` rules | Assistant API response and provenance field |

**Provenance of the demonstration data** (for reviewers):

| Value | Source |
|---|---|
| Rahman Traders, ৳3,00,000 order value | Supplied screenshots |
| Original: lowest −৳50,000, reserve ৳50,000, gap ৳1,00,000, first day below 25 June 2026 | Supplied screenshots |
| Recommended 34% → ৳1,02,000 / ৳1,98,000, lowest ৳52,000, +৳2,000, Safe | Supplied screenshots |
| Custom 40% → ৳1,20,000 / ৳1,80,000, lowest ৳70,000, +৳20,000, Safe | Supplied screenshots |
| Rahman's original terms = 0% upfront; delivery 20 Jun 2026; payment dates 10 Jun and 20 Jul 2026 | **Synthetic** (assumptions so the UI can render) |
| Every other Rahman percentage (5%, 10% … 100% except 0, 34, 40) | **Synthetic** |
| Karim Garments (safe) and Noor Fabrics (unsafe), all values | **Synthetic** |
| Without-order figures, supplier costs and supplier +5% results | **Synthetic** |
| All chart line shapes (`chart.without`, `chart.plans`, including the Rahman 40% line) | **Synthetic, illustrative.** Lowest points and first-below-reserve dates match the fixtures |
| 30% business policy limit | **Synthetic** |

Percentages without a fixture show "This plan needs a fresh check" in the prototype rather than an invented number. The developer panel's readout shows whether the current result is `SCREENSHOT (verified)` or `synthetic fixture`.

---

## 8. Business policy enforcement

The prototype treats **financial safety**, **business policy** and **approval permission** as three independent signals. Production must keep them separate in the data model, the UI and the server.

- The policy (for example, an upfront limit) comes from the business's settings (INSPECT §1-6). Don't hard-code 30%.
- **B:** show a limit marker on the slider and the neutral policy note. Users may still explore percentages above the limit to understand the financial effect. Exploring is allowed. Confirming is not.
- **G:** the Business policy check fails when the plan breaks the policy, and Confirm is not rendered. A plan that is financially safe but breaks policy is **not eligible for approval**.
- **Server:** the approval endpoint must reject a policy-violating plan even if a client sends it. If the server doesn't enforce this today, report it as a gap. Don't rely on the UI alone.
- If the engine's recommendation already respects policy, show it. If not, show the recommendation *and* the policy note (as in the prototype, where 34% is above a 30% limit and the best compliant 30% still leaves a ৳10,000 gap). Confirm which behaviour the engine has (INSPECT §1-5/6).

## 9. Permission enforcement

- Get "can approve" from the server's user, role or capability data (INSPECT §1-7). Never from a client flag.
- Users without permission can view everything and explore plans. On G they see the permission check fail and the note "Ask your business owner to confirm this order.", with **no approval button**.
- The server must reject unauthorised approvals regardless of the UI.
- If the product has an existing "request approval" flow, offer it in place of "Back to plan". Don't invent one.

## 10. Ask OrderFit: AI context handling

- Open the assistant **scoped to one order.** Pass the order's identity and context the way the existing integration does (INSPECT §1-9).
- **Conversations are keyed per order** and never mixed. Opening D for another order shows that order's own history (empty in the prototype).
- Show context at the top: customer, order value, and whether an unsaved draft exists. If the existing assistant contract supports it, pass the draft as *context only*.
- **Advisory only.** No "Apply changes", "Confirm order" or anything that changes the order from the chat. Every financial answer ends with "Your original order hasn't changed."
- What-if answers: one short explanation plus a compact **Original vs What-if** comparison (verdict, lowest projected cash, falls below reserve). The **numbers come from the engine** via the assistant's tool or engine call, never from model-generated text.
- Response types to support: supported answer · missing information (ask for it, with quick replies where useful) · unsupported (say so plainly and offer the consultant).
- **Provenance:** render the assistant's real provenance field as "AI live" or "Template" (template fallback). The prototype's "· prototype demo" suffix is only there because nothing is connected. Drop it in production.
- Clear assistant caches on logout or business change.

## 11. Back-navigation state preservation

- The draft plan (percentage, dates, the latest result and its input key) is **per order** and lives above the screen components, in a store or navigation-scoped state. It must survive B → D → B, B → F → B, B → E → B and B → G → B.
- Returning to B must not re-trigger a check if the stored result matches the current inputs.
- Scroll position on B should be restored when coming back.
- The chat transcript is per order and survives leaving and re-entering D.
- Decide (and document) when a draft is discarded. The prototype keeps it until reset. Recommended: keep it for the session, discard it after a confirmation or after the order's saved terms change, and clear everything on logout or business switch.

## 12. Component responsibilities

| Component | Responsibility | Must not |
|---|---|---|
| `PlanScreen` (B/B′) | Owns layout. Reads the per-order draft. Dispatches changes | Compute financial results |
| `PercentageControl` | Input, steppers, slider, markers, reset. Emits integer % | Call the API directly |
| `PaymentBreakdown` | Shows amounts and dates for the draft | Hold its own copy of the dates |
| `PlanResultCard` | Renders the check state for the *current* input key | Show a result whose key ≠ current inputs |
| `PolicyNote` | Renders the server policy evaluation | Merge with cash-safety colour or verdict |
| `ReviewScreen` | Shows the plan plus three checks, gates the approve button | Render approve unless all three pass |
| `AskOrderFitScreen` | Order-scoped chat, provenance, comparison | Offer apply or confirm actions |
| `NextStepGrid` (C) | Lays out Ask OrderFit, Change payment terms, Other options and the financial-details link. Hides unsupported options and reflows the grid | Add actions or figures, or start a new AI flow |
| `DateSheet` | Edits a copy of the dates. Commits on Save | Mutate the draft before Save |
| `FinancialDetailsScreen` | Binds every value to one active scenario. Orders sections per DESIGN-SPEC §6.15 | Mix scenarios, fabricate series, hard-code order values |
| `FinancialHero` | Funding gap or safety margin by engine result and verdict | Show a gap warning for a safe scenario |
| `ScenarioComparison` | Without vs with order, each coloured by its own assessment, plus the impact strip | Colour by position. Call the impact a loss or cost |
| `CashChart` | Real series, shading below reserve, lowest marker, tap/drag/keyboard readout | Interpolate or invent points. Block vertical scroll |
| `ExplanationSheet` | Plain-language metric explanations from the active scenario | Assume a gap split that doesn't reconcile |

## 13. Loading and error states

| Situation | UI |
|---|---|
| Opening an order | Use the app's existing screen-loading pattern. Don't show stale assessments from another order |
| Reassessment in flight | Result card "Checking your payment plan…" with spinner and skeleton. Review disabled |
| Reassessment failed | "We couldn't check this plan." plus *Try again*. Not a red verdict |
| No feasible plan | Screen C no-solution block (engine-driven) |
| Assistant slow | Typing indicator. Composer disabled until the reply arrives |
| Assistant failed | Show the template fallback if the service provides one; otherwise a plain error with retry |
| Approval failed or rejected (stale, policy, permission) | Stay on G. Explain in plain words. Offer the way forward |
| Feature not available (financing, PDF…) | Hide the entry. Don't show a dead control |

## 14. Responsive layout

- Design width 390 px. Support 320–430 px. See `DESIGN-SPEC.md` §9.
- One scrolling region per screen. The header and footer are outside it, with safe-area insets. The footer never overlays content.
- The keyboard must not cover the chat composer or the focused percentage or date input.
- Respect OS font scaling up to at least 130 % without clipping financial figures (let them wrap or scale, never truncate amounts).
- No horizontal scrolling at any supported width.

## 15. Acceptance criteria

Functional
- [ ] Safe, needs-changes and risky orders open A, B and C respectively, based on the engine verdict.
- [ ] No internal order IDs are displayed on A–G.
- [ ] B shows identity → problem → solution → slider → payments → result → one primary action in one scroll, with no intermediate screens.
- [ ] The slider, steppers and typed percentage all drive the same value (0–100). Reset returns to the engine recommendation.
- [ ] Payment amounts update immediately. The result switches to Checking at once and never shows a result for other inputs.
- [ ] With engine fixtures equal to the screenshot values, B shows: 34% → ৳1,02,000 / ৳1,98,000, "This plan works.", ৳2,000. 40% → ৳1,20,000 / ৳1,80,000, ৳20,000. Original funding gap ৳1,00,000.
- [ ] Saving new dates triggers reassessment. Cancel keeps the previous dates.
- [ ] B → D → B, B → F → B and B → E → B keep the percentage, dates and result.
- [ ] Chats are per order. The assistant has no apply or confirm action and always states that the original order hasn't changed. Provenance (AI live or Template) comes from the response.
- [ ] F follows the exact hierarchy in `DESIGN-SPEC.md` §6.15. The comparison appears before the chart. Every value comes from the engine for one active scenario (safe, unsafe and adjusted drafts tested).
- [ ] F hero shows the funding gap (unsafe) or cash above reserve (safe). The date card appears only when the scenario falls below the reserve. Comparison statuses come from each scenario's assessment.
- [ ] F chart uses the engine forecast (no illustrative points remain), shades only real shortfalls, shows tap/drag/keyboard readouts and doesn't block vertical scrolling.
- [ ] The explanation sheet uses the active scenario's figures and only shows a gap split when it reconciles.
- [ ] F links to the existing full calculation, decision report PDF and consultant support. Disclosures are unchanged.
- [ ] G renders the approval button only when cash safety, business policy and permission all pass. Otherwise it shows the reasons and no enabled approval control.
- [ ] Approval sends the reviewed assessment version. Success is shown only after the server confirms. Back cannot return to G afterwards.
- [ ] C never shows a confirm or approve action and doesn't claim every order can be fixed.
- [ ] C's "What you can do" grid matches `DESIGN-SPEC.md` §6.5a. Each card is fully tappable, opens the existing destination with this order's context and draft, and hides unsupported options without leaving gaps.
- [ ] Server-side: unauthorised and policy-violating approvals are rejected (verify, or report as a gap).

Visual and accessibility
- [ ] Tokens match `DESIGN-SPEC.md` (after mapping brand and font to the existing OrderFit tokens).
- [ ] Light mode only. There are no dark cards, gradients (except the slider fill) or decorative illustrations.
- [ ] Verified at 320, 375, 390 and 430 px with no horizontal overflow and no content hidden behind the footer.
- [ ] Touch targets are at least 44 px. Text contrast is at least 4.5 : 1. Screen-reader labels exist for the slider, steppers, badge and result changes.
- [ ] Reduced-motion preference respected.

Process
- [ ] Inspection notes (§1) recorded. Any missing contract (recommendation, feasibility, policy evaluation, permission, series, provenance) reported, not invented.
- [ ] Existing tests still pass with meaningful assertions. New tests cover the stale-result guard, the three-check approval gate, and per-order chat isolation.

---

## Appendix A: Using the prototype

Open `orderfit-ux-prototype.html` in any modern browser (works offline from `file://`).

- **Desktop (window ≥ 860 px):** the app sits in a centred mobile viewport. The **Prototype controls** panel on the right is for reviewers and is not part of the app:
  - Open the safe, accept-with-changes or unsafe order.
  - Toggle **Policy restriction** (30% limit), **Approval restriction** (no permission), **Loading state** (the check never finishes) and **Calculation failure**.
  - Switch Ask OrderFit provenance between **AI live demo** and **Template demo**.
  - Jump straight to any screen A–G (including the confirmed state and a custom 40% plan).
  - Switch the app width between 320, 375, 390 and 430 px.
  - **Reset prototype.**
  - A readout shows the current screen, order, percentage, check status and whether the result came from a **screenshot-verified** or **synthetic** fixture.
- **Phone or narrow window:** the app fills the screen. The panel is hidden.

Prototype-only behaviour to leave out of production:
- "Prototype:" sentences in result states.
- The "· prototype demo" provenance suffix.
- The "This plan needs a fresh check" / "New dates need a fresh check" states (production always reassesses).
- "Demo only." toasts (production links to the real features).
- "Prototype: nothing was saved or sent."
- The placeholder disclosure text.

## Appendix B: Prototype code map

| Prototype part | Where in the HTML |
|---|---|
| Design tokens | `:root` in `<style>` |
| Demo data | `const DEMO` (top of `<script>`) |
| Stale-result guard | `checkKey`, `requestCheck`, `checkState` |
| B screen | `SCREENS.plan` + `updatePlanUI` + `resultHTML` |
| Review gate | `reviewChecks` + `SCREENS.review` + `ACTIONS.confirm` |
| Chat | `SCREENS.chat`, `answer`, `msgHTML` |
| Date sheet | `openDateSheet`, `saveDateSheet`, `closeSheet` |
| Financial details | `detailsModel`, `fdHero`, `fdChartModel`, `fdChartSVG`, `bindFdChart`, `SCREENS.details` |
| Explanation sheet | `explainItems`, `openExplainSheet` |
| Developer panel | `#dev` + its click handler |
