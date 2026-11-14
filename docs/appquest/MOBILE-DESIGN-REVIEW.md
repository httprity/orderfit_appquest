# OrderFit mobile prototype review

The [Figma Make prototype](https://reduce-deck-61207897.figma.site/) supplies the visual direction. The [system design](SYSTEM-DESIGN.md), [roles](ROLES.md), and existing API contracts govern the app. OrderFit’s mobile navigation is Overview, Orders, Cash, and More. The Orders tab contains New order. More links to Plan, Messages, Settings, and role-appropriate records.

| Area | Implementation and evidence |
|---|---|
| Authentication | Mock email/password sign-in, registration, sign-out, and role switch were exercised in Expo web. Native credentials use SecureStore. Web tokens, when present, are held in memory. The backend provides the web cookie flow today. Mobile bearer authentication and live registration still need a backend contract and verification. |
| Overview | The mock response displays ৳1,80,000 cash, ৳1,30,000 above reserve, BDT, an as-of date, and synthetic order verdicts. The evidence card shows “25 min in notebook → 2 min in OrderFit” with an anonymized, illustrative label. It makes no measured performance claim. In-session data remains available after a failed network refresh, with a last-result notice. A fresh offline session has no cached results. |
| Orders | The wizard saves a uniquely identified draft with customer and explicit dates. Review displays the saved inputs and findings before confirmation and evaluation. The mock QA-FLOW-01 order produced its own ৳60,000 result. The live code uses the existing versioned draft, review, confirmation, and operation endpoints. |
| Verdict and negotiation | The chart uses saved daily cash series, reserve, server-reported minimum and first breach. The bookkeeper summary previews ref, date, currency, value, terms, and reserve context. Expo web copy was verified. Android and iOS use native sharing. Negotiation lists deposit, supplier-term, and financing options supplied by the evaluation, with the selected option’s chart. |
| Approval and replies | Exact prepared content is reviewed before password step-up. The success indicator requires a successful sandbox run and respects reduced motion. The mock status advances to Awaiting reply and records a sandbox timeline entry. Live conversation screens read preparation records, show reply evidence, and allow authorized users to review recorded proposals before reassessment. ACK/REVIEW are labelled as demo examples. Live delivery and reply write paths still require backend testing. |
| Cash | The app shows cash flow and dated inputs. QA-CASH-01 was entered and displayed in the mock register. Live writes use the business profile’s financial revision and an idempotency key. A manually recorded transaction is identified as such. |
| Applink | Plan explains the distinction between OrderFit access and subscription activation. No OTP can be requested while the subscription price is TBD. The one-off amount is a separate disclosure and currently unavailable. The existing backend charge status contract reserves PAID for a confirmed provider result. SMS copy names reserve breaches, evaluations, approvals, STATUS and STOP. |
| Roles | Owner, risk officer, commercial lead, auditor, and viewer appear using session roles. The UI mirrors the repository’s prepare, execute, finance, audit, and member-management permissions. The browser verified viewer restrictions, the customer, payee, financing, team and audit read views, and the notification empty state. The server remains authoritative. |
| Accessibility and language | Shared controls use 48dp minimum interactive targets. The browser measured visible Verdict/share targets at 360 × 800. The palette check covers 44 foreground/background pairs against 4.5:1. English and Bangla, Home and Verdict light/dark states, skeletons, and the final share preview were exercised in Expo web. Device font scaling, full-screen accessibility, and fluent end-to-end copy review remain open. |

## Figma Make visual alignment

| Figma Make pattern | Where it appears in Expo |
|---|---|
| Teal cash hero, rounded order tiles, compact verdict pills and warm surfaces | Overview and Orders, with the evidence card and dated cash context on Overview |
| Full-width progress bar, step badge and outlined fields | New order, with the same fields reused across registration and payment forms |
| Single cash-result card with reserve line, shaded cash series, dated markers and a calculation sheet | Saved Verdict and Negotiation, including the advance stops and day selector |
| Centered approval heading, compact amount summary, message bubble and checkmark | Review and sandbox status screens, with password step-up and exact message preview |
| Date badges, linked timeline, filled cash tile and dashed projection tile | Cash and its record-payment sheet |
| Conversation cards, filters, date pills and tinted message bubbles | Messages and order-level history, using prepared messages and recorded replies |
| Dark profile banner, preference tiles, swatches and component examples | More, Settings and Design system. Plan and records use the same cards and controls. |

The visual pass was checked in Expo Web at 360 × 800 in mock mode. The browser covered sign-in, registration layout, Overview, Orders and the first new-order step, the A104 Verdict and bookkeeper sheet, both advance dates, sandbox approval and its timeline, Cash and its record-payment sheet, Bangla Settings, the design-system preview, and the Plan number-link gate. Native layout and live services remain subject to the acceptance gates below.

The synthetic A104 scenario starts with ৳1,80,000, an order of ৳3,00,000, a ৳50,000 reserve, and a ৳1,20,000 advance. The fixture reports a ৳70,000 minimum on day 1 and −৳30,000 when the advance arrives on day 8. The executable check compares chart troughs, first breaches and advance dates with the fixture summaries. Synthetic arithmetic runs in the mock adapter. Live screens format backend figures. SVG numeric conversions position chart marks.

The verification pass at `2a882da` used Expo web mock mode at 360 × 800. Sign-in, order creation and evaluation with Bangla digits, sandbox approval and its timeline, and the cash register round-trip passed. The browser also confirmed that the unset subscription price disables the OTP request.

Typecheck, lint, Expo Doctor (20/20), and the fixture and 26 contrast assertions passed. `npx expo export --platform all` produced Android, iOS, and web bundles. From `mobile/`, run `node --experimental-strip-types scripts/check-prototype.mjs` to repeat the fixture and palette assertions. Run `python scripts/tasks.py check` from the repository root to verify the generated [task tracker](tasks.json).

FE-01, FE-03, FE-04, and FE-07 meet their acceptance criteria. FE-02, FE-05, and FE-06 need BE-01 and a configured live API. FE-08 needs the full phone demo and live password step-up relies on BE-02. FE-09 needs separate subscription and one-off price disclosures and the provider contract. FE-10 needs a full device truncation and copy pass. No Android device or emulator was available during this pass.

The mobile port is ready for prototype review in mock mode. Release acceptance still requires live mobile sign-in and authenticated workflow checks, Applink pricing and provider verification, and the full phone demo.
