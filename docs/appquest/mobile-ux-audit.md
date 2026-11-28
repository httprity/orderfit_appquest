# Mobile UX audit

Reviewed the OrderFit Expo app on 28 November 2026 using synthetic data. The main journeys were signing in, creating an account, checking an order, reviewing terms, recording cash and finding business settings.

| Design question | Decision and evidence |
| --- | --- |
| Should sign-in fit on one screen? | At default text size, prioritize the two fields and the submit button. At 360 × 640 the English button originally ended at pixel 661. It now ends at 507 in English and 535 in Bangla. The illustration gets shorter on compact phones and gives way to the form in short landscape windows. Vertical scrolling keeps the secondary action and validation messages reachable. |
| What must a new account provide? | Business name, email and password appear first. An expandable section offers advance policy and cash settings. Collapsing it preserves edits. Tested a mock registration with the section collapsed after selecting a policy. |
| Can someone complete a form by keyboard? | Enter advances from sign-in email to password and submits from the password field. Password visibility has a labeled control. Submitting incomplete registration focuses the first invalid field. Web inputs identify their associated error text. |
| Do preferences survive a return visit? | The device remembers language and appearance. System appearance remains the initial choice. Switching language updates the web document language. Tested reload after choosing English and dark appearance. |
| Can someone predict where navigation will take them? | The four primary destinations have text labels and a visible selection. Exercised navigation as an owner and a viewer, including returning from settings, cancelling a cash sheet and backing up through an order draft with its values preserved. |
| Can someone distinguish records from actions? | Read-only list rows render as content. Action rows retain their button role and chevron. Long row descriptions can wrap. Scrollable record lists can receive keyboard focus on web. |
| Can someone tell what happened? | Errors and success messages have announcement semantics. Busy buttons keep their accessible names. Tested registration validation and success, and scanned the unavailable-order view. The shared query view provides loading and retry states, and individual screens supply empty states. |
| Are decisions legible and deliberate? | The repository contrast check passed 56 color pairs. Review checkboxes expose their checked state. Reviewed the sandbox approval gate for role, fresh inputs, acknowledgement and password. Browser walkthroughs exercised the earlier review steps. |
| Are overlays and motion usable? | The payment-entry sheet has an accessible name. Escape closed it and returned focus to its trigger. The glass tab selector crossed intermediate positions with motion enabled and went straight to the selected tab with reduced motion. Sheets also read the device motion preference. |
| What happens when text or the viewport changes? | Checked sign-in in both languages at 320 × 568, 360 × 640, 390 × 844, 640 × 320 and 1280 × 800. At 320px wide, doubled rendered text sizes on both account screens and the four primary destinations. The text-width check found no horizontal overflow, and the sign-in secondary action remained reachable by scrolling. |

Automated Chromium accessibility scans covered account access, the primary tabs, settings in both themes, a cash-entry sheet, order entry and review, plan and messaging routes, and business records. The scans found missing decorative image alternatives, a missing checkbox state and a read-only list that could not receive keyboard focus. All three passed on rerun.

The browser exercises used the mock adapter. Physical keyboards and on-screen keyboards on iOS and Android, VoiceOver, TalkBack, native font scaling and live provider transactions still require separate verification. The enlarged-text check used browser-applied styles. This audit did not include observed usability sessions with business owners.

The layout and feedback decisions draw on the W3C guidance for [reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html) and [status messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html).
