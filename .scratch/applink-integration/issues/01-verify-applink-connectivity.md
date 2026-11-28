# 01: Verify Applink connectivity

**What to build:** Prove the target OrderFit backend can reach the configured Applink application and prepare the environment for Limited Production testing.

**Blocked by:** None (can start immediately).

**Status:** claimed

**Type:** task

- [ ] Confirm the intended application, enabled SMS, Subscription and OTP services, secret-store configuration, allow-listed egress, registered HTTPS callbacks, and whitelisted test-number setup. Record any provisioning gap.
- [ ] With the authorized operator's API access configured in backend secrets, run `base_size` from the target backend and record the Applink status. A pass requires `S1000`; treat any other result as a failed smoke test and record the reason.
- [ ] Record sanitized environment and connectivity evidence. Keep callback delivery and handset acceptance open for ticket 05. This ticket uses a read-only carrier operation.

## Verification on 2026-11-27

- The project provisioning record identifies the intended Banglalink application with SMS, Subscription and OTP enabled. The operator supplied the key in the Git-ignored local backend environment. Hosted secret injection and the whitelisted test-number setup still need confirmation.
- One HTTPS subscription base-size request from a one-off local mobile API container returned `E1303`. Applink reached its application-level response and rejected the container's outbound IP. Allow-list the intended runtime's egress and rerun there. Only `S1000` passes this gate.
- The project provisioning record lists HTTPS callbacks for SMS MO and subscription notifications. The checked-in Render blueprint deploys the legacy API. Confirm the currently registered URLs route to the mobile backend before ticket 05. Callback delivery and handset testing remain open.
