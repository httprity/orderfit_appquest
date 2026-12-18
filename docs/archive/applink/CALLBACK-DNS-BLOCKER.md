# AppLink callback release status

## Production verification on 18 December 2026 (Dhaka)

The Sydney API runs release `ee0c0e7` based on `c1d6a57`. Only SMS MO accepts
the exact provider-confirmed gateway 182.160.115.129 or successful FCrDNS,
after the MO secret matches. Caddy overwrites X-Forwarded-For with the remote
host. Uvicorn trusts only the Caddy peer. HTTPS remains public.

Before the release, nine subscription notifications from this gateway failed
DNS and one DLR failed token verification. Each still requires its own token
and FCrDNS. Confirm the private DLR registration with support and obtain a
route-specific source decision for both. A successful HTTP ACK alone does
not establish processing. Never replay old carrier events as consent.

PostgreSQL 17 backup restored in isolation at 0042 with 47 application
tables. Only `0043_mobile_status_reply` was applied. A restricted runtime user
can check eligibility without reading the subscription table. Automatic
financial SMS and diagnostic mode remain off. STATUS requires confirmed
per-part pricing, consent and an eligible exact carrier address.

Targeted mock and disposable PostgreSQL tests passed across runs (87 distinct
cases). Two database startup failures cleared on tmpfs. The signup configuration
case passed alone and in the 13-test activation rerun after an initial failure.
No paid calls. External frontend, health and readiness returned 200. Anonymous
subscription reads returned 401. No authenticated UI walkthrough was run.

For API rollback in /opt/orderfit, verify the active image is still the
ee0c0e7 release. Retag `orderfit-mobile-api:before-mo-ee0c0e7` as
`orderfit-mobile-api:sydney`, then run
`docker compose up -d --no-deps --no-build --force-recreate api`.
Recheck health and readiness. Leave the additive 0043 function in place.
Never restore over live data as a routine application rollback.

## Historical investigation before this release

Status: **persistent.** AppLink's SMS gateway peer (observed: `182.160.115.129`) has no PTR record. Our callback authentication requires forward-confirmed reverse DNS to `applink.com.bd` or a real subdomain, so by default every MO and DLR from that peer is rejected at the `dns_rejected` step before the handler runs.

This document records the problem, the temporary scoped exception already used for the MO diagnostic, the current state, and the exact ask for AppLink support that would remove the exception for good.

## Evidence of the issue

- `host 182.160.115.129` from the production host returns `NXDOMAIN` on `129.115.160.182.in-addr.arpa`.
- Forward DNS for `applink.com.bd` resolves to `182.160.118.212`; `api.applink.com.bd` to `182.160.99.188`. The peer IP is in the same `182.160.0.0/16` block, so it is clearly AppLink infrastructure.
- Three independent samples recorded `reason=dns_rejected` from peer `182.160.115.129` on our `/applink/callbacks/sms/mo/{token}` route before we installed the scoped exception.
- After the diagnostic MT on 2026-12-09 19:28:50 UTC, AppLink POSTed a DLR from the same peer at 19:30:57 UTC. That POST was rejected with `reason=token_rejected` (URL token mismatch), but had the token matched it would have hit `dns_rejected` next — the FCrDNS step runs on the DLR endpoint too and no scoped exception exists for DLR.

## What we did and have since removed (MO only)

Commit `6710d27` on branch `cursor/sms-mo-identifier-8b6b` added:

- Settings field `APPLINK_MO_DIAGNOSTIC_ALLOWED_SOURCE_IPS: list[str]`.
- A new keyword-only parameter `dns_bypass_ips: frozenset[str]` on `authorize()`, consulted only after `tokens_match` succeeds. It lets the SMS MO handler accept a listed peer even when DNS fails.
- Six focused tests in `backend/tests/test_callback_auth.py` covering: accept-with-challenge, reject-without-challenge, reject-unlisted-peer, reject-bad-token, reject-forwarded-header-spoof, and does-not-apply-to-delivery-report.

The exception fired exactly once in production (for the MO at 19:05:51 UTC) and was retired in the same session by removing both `APPLINK_MO_DIAGNOSTIC_CHALLENGE` and `APPLINK_MO_DIAGNOSTIC_ALLOWED_SOURCE_IPS` from `/opt/orderfit/runtime.env`. The code path remains in the image but is dormant: with no configured bypass IP and no challenge, the MO handler passes an empty bypass set exactly like the DLR and subscription endpoints do.

## Current state

- Strict FCrDNS is restored on every callback. No peer bypass is active.
- No subscription-notification, delivery-report or SMS MO callback can be processed from a peer without a working PTR → forward A chain to `*.applink.com.bd`.
- DLR URL in the AppLink portal does not match our configured `APPLINK_CALLBACK_DELIVERY_REPORT_TOKEN` (API fingerprint `sha6=1b20cf`). The DLR URL must be re-pasted from the private file at `C:\Users\User\AppData\Local\orderfit-callback-urls.txt` before DLR can be received at all.
- Even after the portal fix, DLR will hit `dns_rejected` until either AppLink publishes PTR or we install a scoped bypass for the DLR endpoint under the same discipline as the MO bypass (time-boxed, IP-listed, secret-gated).

## Permanent resolution — ask for AppLink support

Open a single ticket to `support@applink.com.bd` with this content:

> Subject: Publish PTR records for SMS callback gateway (application APP_019222)
>
> Hello,
>
> For application `APP_019222` on shortcode `21213`, your SMS Mobile Originated (MO) callback and Delivery Report (DLR) callback POSTs are reaching our endpoint from source IP `182.160.115.129`. Our callback authentication combines a 256-bit URL secret with forward-confirmed reverse DNS to `*.applink.com.bd`, as described in the standard operator security guidance. The peer IP currently has no PTR record (NXDOMAIN on `129.115.160.182.in-addr.arpa.`), so we cannot authenticate the sender by DNS.
>
> Could your network team please:
>
> 1. Publish a PTR record for `182.160.115.129` (and any sibling IPs the SMS MO or DLR gateways rotate through) pointing to a real subdomain of `applink.com.bd` whose forward A record includes the same peer IP; or
> 2. Share the list of source IPs and the hostname(s) your SMS MO and DLR gateways will present, so we can whitelist them against a named subdomain you intend to announce.
>
> Once the PTR → A chain resolves, our endpoint will accept your callbacks without any application-specific exception.
>
> Secondary question: for request IDs `1120616450566402` and `1120616570597670` (both returned `E1951` on SMS send), could you confirm the meaning of `E1951` for these requests? `E1951` is not in your public `/docs/sms` status-code list. We now have evidence that address format was the root cause — once we used the carrier-issued masked `tel:…` identifier from an authenticated MO, `sms/send` returned `S1000` on the request and on the destination (request ID prefix `112100128051`). We would still like your confirmation on the meaning of `E1951` for the earlier failed requests so we can close our internal findings.
>
> Thank you.

Reply volume expected: short confirmation plus a DNS change ticket number. Follow-up can be done out of session.

## Fallback: scoped DLR bypass (only if urgent)

If a DLR window is needed before AppLink publishes PTR, the same scoped bypass pattern can be applied to the delivery-report endpoint. That requires:

- A new settings field, e.g. `APPLINK_DLR_DIAGNOSTIC_ALLOWED_SOURCE_IPS: list[str]`.
- Wiring the bypass set into the DLR handler the same way the MO handler is wired today.
- Focused tests mirroring the MO tests (`test_callback_auth.py`).
- Operator approval in writing.

The MO bypass pattern is intentionally per-endpoint; it is not a global toggle. A DLR bypass would be a new change, not a reuse of the MO bypass.

## What this blocker does NOT affect

- Outbound SMS to a handset still works. The first live operator diagnostic MT on 2026-12-09 19:28:50 UTC was confirmed delivered despite the DLR-side auth gap.
- Carrier-side `requestId` and `messageId` are available from our `sms/send` responses, which we store on success.
- Our audit evidence (Session Manager command record + the `/opt/orderfit/operator-sms-attempts.jsonl` audit file once ownership is fixed) remains complete without DLR.

The DLR is a server-side observability signal, not a user-facing outcome. Treating it as nice-to-have while the DNS ticket is open is reasonable.
