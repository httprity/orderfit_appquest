# Mobile design review

The [Figma Make prototype](https://reduce-deck-61207897.figma.site/) provides the visual direction. [System design](SYSTEM-DESIGN.md) and [roles](ROLES.md) define the mobile flow, supported actions, and data requirements. The review uses the published prototype and the Expo web app in mock mode at 360 × 800.

## 1. Gap table

| Requirement | Expected | Source | Status |
|---|---|---|---|
| Shared UI | Signal mark, teal and warm paper palette, rounded cards, status pills, accessible controls | [ui.tsx:27](../../mobile/src/components/ui.tsx#L27), [theme.ts](../../mobile/src/constants/theme.ts) | OK for the compared screens. Full accessibility and native checks remain open. |
| Sign-in | Centered mark, language pill and single card with email/password | [sign-in.tsx:13](../../mobile/src/app/sign-in.tsx#L13) | OK in mock mode. Live sign-in depends on BE-01. |
| Sign-up | Registration with real error states under FE-02 | [Task tracker](tasks.json) | Missing. |
| Overview and Orders | Current balance, reserve, as-of date, recent orders and separate order list | [Overview:14](../../mobile/src/app/(app)/(tabs)/index.tsx#L14), [Orders:10](../../mobile/src/app/(app)/(tabs)/orders.tsx#L10) | OK in mock mode with four distinct customer names. |
| New order | Create → save inputs → review and confirm → evaluate and poll → saved verdict | [Wizard:18](../../mobile/src/app/(app)/deals/new.tsx#L18), [hooks.ts:130](../../mobile/src/lib/api/hooks.ts#L130) | Different. Three wizard stages work. The mock submit opens seeded A104. The live hook handles review and confirmation in one submit. A separate review of the backend snapshot and findings remains missing. |
| Verdict | Show server scenario, cash series, reserve and first breach | [Verdict:16](../../mobile/src/app/(app)/deals/%5Bid%5D/index.tsx#L16), [CashChart.tsx:21](../../mobile/src/components/CashChart.tsx#L21) | Different. Current and revised terms render. The baseline tab uses an overview trough value and has no independent feasibility result. |
| Negotiation | Compare supported terms with a cash preview | [Negotiate:12](../../mobile/src/app/(app)/deals/%5Bid%5D/negotiate.tsx#L12) | Different. Selecting a deposit option changes the server-series chart and trough. Delay sensitivity retains every server entry. Independent supplier-term and financing controls are missing. |
| Approval | Exact message review, password step-up and sandbox dispatch | [Approve:13](../../mobile/src/app/(app)/deals/%5Bid%5D/approve.tsx#L13), [hooks.ts:185](../../mobile/src/lib/api/hooks.ts#L185) | Different. Mock owner approval shows sandbox success. Live bundle strategy and dispatch remain unverified. |
| Timeline and reply | Distinguish approval, transport, customer response, and resulting review | [Thread:12](../../mobile/src/app/(app)/deals/%5Bid%5D/thread.tsx#L12) | Missing for the full timeline and reply reassessment. Mock thread renders prepared messages per order. |
| Cash and record payment | Server-provided chart and dated events. Idempotent edits that round-trip | [Cash:11](../../mobile/src/app/(app)/(tabs)/cash.tsx#L11), [hooks.ts:226](../../mobile/src/lib/api/hooks.ts#L226) | Different. Chart, events and entry sheet render. Mock writes return success without adding an event. The live revision is a placeholder. |
| More, Settings and Design system | Read views, language and theme, reserve, component examples | [More:11](../../mobile/src/app/(app)/(tabs)/more.tsx#L11), [Records:12](../../mobile/src/app/(app)/more/%5Bkind%5D.tsx#L12), [Settings:27](../../mobile/src/app/(app)/more/settings.tsx#L27), [Design:7](../../mobile/src/app/(app)/more/design.tsx#L7) | OK for the mock customer register, settings and samples. Other records and live permissions remain unverified. |
| Plan and Applink | Display plan, price and cadence before consent. OTP links the number. Payment requires a provider-confirmed result | [Plan:13](../../mobile/src/app/(app)/plan/index.tsx#L13), [Link number:12](../../mobile/src/app/(app)/plan/link-number.tsx#L12), [Payment:12](../../mobile/src/app/(app)/plan/pay.tsx#L12) | Different. Mock OTP changes the status to Active. The payment screen displays the missing price and still exposes Start payment. No charge was started. |
| Roles and allowed actions | Owner or commercial lead can write. Owner or risk officer can approve. Order actions respect server capabilities | [hooks.ts:23](../../mobile/src/lib/api/hooks.ts#L23), [Approve:29](../../mobile/src/app/(app)/deals/%5Bid%5D/approve.tsx#L29) | Different. The role helpers and order capability checks exist. The Plan permission message does not gate every control. Full role and live authorization checks remain open. |
| Loading, empty, error, success, stale and conflict | Distinct feedback with retry where available | [ui.tsx:354](../../mobile/src/components/ui.tsx#L354), [Verdict:16](../../mobile/src/app/(app)/deals/%5Bid%5D/index.tsx#L16), [Approve:13](../../mobile/src/app/(app)/deals/%5Bid%5D/approve.tsx#L13) | Different. Loading, populated and mock approval success were observed. Stale and conflict have code paths. Server errors and recovery remain unverified. |
| Sandbox-only order actions and idempotency | Prepared terms require approval. Writes pass through the app API client. Applink is accessed by the backend | [Approve](../../mobile/src/app/(app)/deals/%5Bid%5D/approve.tsx), [client.ts:87](../../mobile/src/lib/api/client.ts#L87), [applink.ts](../../mobile/src/lib/api/applink.ts) | OK for displayed mock sandbox behavior and client request construction. Live effects remain unverified. |

## 2. Files removed and built

- The inherited removal commit `b767702` retired the old route placeholders and generic theme helpers. The inherited port commit `6613fe8` added the authenticated route group, shared UI, chart, translations and mock adapters.
- This pass updated sign-in, Overview, Orders, More, Settings, the wizard, verdict, negotiation, thread and Cash. It also updated shared UI, palette, date formatting and mock customer records. This pass deleted no files.

## 3. Design and workflow differences

- Email/password occupies the Figma sign-in card. Subscription OTP lives under Plan. Approval uses password step-up and identifies the SMS preview as sandbox.
- Overview, Orders, Cash and More retain the app's tab structure with the prototype's teal-soft active state. SMS messages are reached from an order. The prototype's offline banner is omitted because offline writes and sync have no verified implementation.
- The chart plots `Series.points`, displays the supplied minimum and first breach, and uses `hard_feasible` for option status. The baseline tab displays the first overview sensitivity trough. Numeric conversion in the chart sets SVG coordinates. The app displays the denomination and existing server values.
- The deposit selector uses `option_catalogue` accept options and displays the supplied percentages. The day chips inspect payment-delay sensitivity across all server entries and do not change deposit terms.
- Order entry keeps the existing fields and sends manual-attestation evidence for the entered cost. Cash entry keeps direction, amount, date and reference. The Cash summary labels net movement as net cash flow and the event list can contain expected entries.
- Settings shows the saved reserve. Plan pricing remains TBD. No preset reserve value, subscription price, delivery receipt, buyer response or automatic bank verification was copied from the prototype.

## 4. Open contract and implementation questions

- BE-01 must enable mobile sign-in and live workflow checks. Sign-up and explicit backend review need product and implementation follow-through.
- Confirm the approval bundle strategy, cash-event financial revision source, and original-obligation ID. The wizard still sends a null customer ID and converts entered day offsets into dates with UTC calendar arithmetic.
- Confirm whether the product needs cross-order Messages and a dedicated timeline. A reply may start reassessment after the backend contract exists.
- Confirm pricing and whether an authorized role has a usable plan before testing live consent or payments. Confirm the source for a baseline-only feasibility result.

## 5. Verification

- From `mobile/`, `npm run typecheck` and `npm run lint` passed. `npx expo-doctor` passed all 20 checks.
- The 360 × 800 Expo web session exercised sign-in, language switching, the light/dark views, the Overview avatar, Orders, More, customer records, design samples, all wizard stages, verdict, negotiation, preview and simulated approval, the thread, cash-entry sheet, mock number linking and the payment screen. The prototype's timeline and message cards were reviewed for visual direction. App views with no corresponding prototype page were checked against the shared styles.
- Unverified on a device or simulator, with a live backend, and through live sign-in, create/evaluate, approval, cash-event round-trip, Applink or payment. The mocked outcome does not establish persisted order, cash or provider results.
