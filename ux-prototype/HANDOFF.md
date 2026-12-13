# Handoff: redesigned order decision screens

**Status:** uncommitted changes in the working tree, awaiting review. Frontend only.

## What changed and why

The mobile app's order decision screens were redesigned to follow the UX prototype (`ux-prototype/orderfit-ux-prototype.html`). The old screens showed too much at once; the new flow gives one clear verdict per order and a simple way to make an order work.

### New screen flow

1. **Home and Orders lists:** each order shows customer, reference, value, delivery date and a verdict chip (Safe, Accept with changes, Risky, Not checked).
2. **Order details:** one of three states:
   - **Safe:** "You're good to go", cash above reserve, Accept order.
   - **Accept with changes:** "Almost good to go", extra cash needed, and a *Make it work* control (upfront %, slider, Recommended marker, payment split, live "This plan works" check).
   - **Risky:** "This order is risky", why no plan works, and options (Ask OrderFit, change terms, financial details, talk to a consultant).
3. **Edit payment terms / dates:** the same upfront control, plus a payment dates sheet.
4. **Save and review plan:** saves the new terms, checks and confirms the inputs, and runs a fresh assessment, all inside the new flow. It stops on blocking problems and asks the user to acknowledge warnings.
5. **Review payment plan:** the payments, cash safety, business policy and your permission, then **Accept order**.
6. **Order confirmed:** the agreed payments.
7. **Financial details:** cash above reserve, lowest cash, with vs without this order, a cash-over-time chart, and an explanation sheet.
8. **Ask OrderFit:** a what-if chat with an original vs what-if comparison table. Advice only; it never changes the order.

### Also changed

- **Light and dark mode:** the redesigned screens follow the app theme, with no mixed light and dark parts.
- **Bangla:** all redesigned screens are translated, including Bangla digits, the chart axis and known engine messages.
- **Reliability:** reloading the app or opening an order link directly no longer freezes. Cached data is cleared when the user or business changes.
- **Correctness fixes:**
  - The Recommended plan uses the engine's exact amount, including fractional percentages.
  - Zero upfront shows 0%.
  - Orders that only break business policy are worded as a policy problem, not a cash shortage.
  - An order already short of cash before this one is no longer wrongly blocked.
  - Ask shows "Needs review" instead of "Risky".
- **Demo data:** two orders were added (Karim Garments, safe; Noor Fabrics, risky) so all three states can be seen in demo mode.

## What did NOT change

No backend files, financial engine, API contracts, generated API types, database migrations, authentication or permissions were changed. All money figures come from the engine; the app does no financial maths. Accepting an order still requires a person to tap Accept, and an out-of-date assessment can never be used to accept changed terms.

## Main files

- New: `mobile/src/components/decision/kit.tsx` (shared layout and theme pieces), `SavePlan.tsx` (save and reassess flow), `mobile/src/lib/decision-text.ts` (English and Bangla text, engine message codes, error messages)
- Changed: `OrderDecision.tsx`, `DecisionControls.tsx`, `DecisionState.tsx`, `FinancialDetailsScreen.tsx`, `AskOrderFitScreen.tsx`, `StandaloneOrders.tsx`, `ConsultButton.tsx`, `app/_layout.tsx`, the Home and Orders tabs, `lib/format.ts`, `lib/order-decision.ts`, `lib/mock/data.ts`

## How to try it

Run the app in demo mode and sign in with one of these emails (demo mode doesn't check passwords):

| Email | Role |
|---|---|
| `rafiq@rahmantraders.example` | Owner: can do everything, including **+ New order** on the Orders tab |
| `risk@rahmantraders.example` | Risk officer |
| `sales@rahmantraders.example` | Commercial lead |
| `nasrin@rahmantraders.example` | Viewer: read only |
| `audit@rahmantraders.example` | Auditor: read only |

Any other email signs in as a Viewer, which hides New order and Accept.

## Checks

- Typecheck and lint pass; all 12 mobile check scripts pass.
- Expo exports succeed for web, Android and iOS (demo) and web (live).
- Tested against the real backend API on a throwaway local database: safe, accept-with-changes (13.34% recommendation), risky, policy-only and already-short orders; save and reassess; accept; double-tap protection; stale-assessment rejection; financial details; Ask; English and Bangla; light and dark; switching businesses. Every on-screen figure matched the engine.
- Not yet tested: native phones, the hosted API, switching users in live mode, and draft orders.

## Needs a decision

- **Design approval** for four small additions: the save progress, warning and error states; the "Save and review plan" label; the order reference line under the customer name; the "Not checked" chip.
- **Backend team:** features the frontend can't provide without inventing data are listed in `ux-prototype/INTEGRATION-NOTES.md` (remaining %, with vs without difference, receipt read endpoint, Viewer plan exploration, live report purchase, list verdicts, engine text in Bangla).

## Known limitations

- The older workflow screens (draft orders, the create-order form) keep their old design and show English digits in Bangla mode.
- In live mode, Viewers and Auditors can't explore payment plans because the server doesn't allow it yet.
