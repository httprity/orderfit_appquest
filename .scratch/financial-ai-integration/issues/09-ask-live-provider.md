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
