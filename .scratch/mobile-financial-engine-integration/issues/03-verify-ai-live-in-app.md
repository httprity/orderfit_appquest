# 03: Verify genuine AI live in the app

**What to build:** Produce the in-app evidence that closes AppQuest BE-09 with the configured live provider. See the [integration spec](../spec.md).

**Blocked by:** [02: Run a what-if preview from the mobile app](02-mobile-what-if-preview.md). Provider setup can proceed in parallel.

**Status:** ready-for-agent

Category: enhancement

- [ ] A real mobile app request against a confirmed order returns live provenance, a visible **AI live** badge, and an engine-backed comparison.
- [ ] Record the tested app and backend environment and the observed provenance without exposing credentials, raw customer data, or private financial material. Confirm fallback remains accurately labelled when used.
- [ ] Record BE-09 acceptance evidence in the AppQuest tracker only after observing the genuine in-app result.
