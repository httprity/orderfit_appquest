# 09: Verify Ask with the live provider

**Status:** ready-for-agent

**Category:** enhancement

**Blocked by:** [06: Ask OrderFit about a confirmed order](06-ask-template.md)

**Spec:** [Financial AI integration](../spec.md)

## What to build

Verify the installed order sheet can use the configured live provider for a question that requires interpretation and still honors confirmed-order boundaries.

## Acceptance criteria

- [ ] Use an authorized test environment and server-side provider configuration. Send only needed interpretation context and keep credentials and private financial data out of evidence.
- [ ] Capture a provider-path answer from the installed app with provenance. Evidence from a template answer is recorded separately.
- [ ] Verify provider failure and an in-flight stale-context case. The app shows the applicable response and never displays obsolete figures or applies changes.
- [ ] Record the tested environment and app/API revision. Leave the provider gate open if configuration or deployment access is unavailable.

## Verification record

The live-provider gate remains open. In the workspace and shell checked at API/app source revision `f5db29d`, the mobile AI settings were available in the example and Compose configuration. No populated local server settings or authorized installed-app target with live-provider access were available for this check. No installed build or deployed API revision was verified, and no live calls were made.

[Ticket 06](06-ask-template.md) records the disposable PostgreSQL API verification. The Ask API test injects a fake provider and checks that the request contains `canonical`, `question` and `kinds`. A successful injected response reports `mock` provenance. An injected timeout returns template clarification with `TIMEOUT` provenance. When a concurrent cash-settings change advances the revision during either injected response, the API returns `STALE_CONTEXT` and clears figures, answer text, options and pending clarification. These are recorded API results. The installed-app template walkthrough is tracked in [ticket 08](08-coordinated-rollout.md).

To close this gate, use an authorized installed build and API test environment with a synthetic confirmed order and approved provider usage. Configure `ORDERFIT_MOBILE_AI_MODE=live`, `ORDERFIT_MOBILE_AI_API_KEY`, `ORDERFIT_MOBILE_AI_BASE_URL` and `ORDERFIT_MOBILE_AI_MODEL` on the server. Ask a provider-path question such as “Imagine the buyer settles the balance 14 days after it is due” and confirm live interpretation provenance. Exercise a controlled provider failure and an in-flight revision change, then verify the sheet shows the applicable response without stale figures or saved-order changes. Record the environment, installed app and API revisions, provenance and outcomes without including credentials or private data.
