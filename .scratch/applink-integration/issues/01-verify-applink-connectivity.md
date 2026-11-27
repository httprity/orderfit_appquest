# 01: Verify Applink connectivity

**What to build:** Prove the target OrderFit backend can reach the configured Applink application and prepare the environment for Limited Production testing.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

**Type:** task

- [ ] Confirm the intended application, enabled SMS, Subscription and OTP services, secret-store configuration, allow-listed egress, registered HTTPS callbacks, and whitelisted test-number setup. Record any provisioning gap.
- [ ] With the authorized operator's API access configured in backend secrets, run `base_size` from the target backend and record the Applink status. A pass requires `S1000`; treat any other result as a failed smoke test and record the reason.
- [ ] Record sanitized environment and connectivity evidence. Keep callback delivery and handset acceptance open for ticket 05. This ticket uses a read-only carrier operation.
