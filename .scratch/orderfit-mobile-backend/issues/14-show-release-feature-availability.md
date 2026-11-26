# 14: Show feature availability in the release build

**What to build:** Give users an accurate account of which visible features are available against the standalone API in the release build.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Visible release features work against the standalone contract or explicitly show that they are unavailable. Unavailable actions cannot report a simulated success.
- [ ] Cover document extraction, interactive Order Fitting, buyer replies, legacy-only registers and Applink Plan actions wherever they appear in the release UI.
- [ ] Preserve development mock mode and verify that the release mode does not substitute mock data during an API failure. Inspect loading, error and unavailable states.
