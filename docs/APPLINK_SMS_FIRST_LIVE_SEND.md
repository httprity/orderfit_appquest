# AppLink SMS first live send — evidence

Status: **MT, MO and operator diagnostic MT confirmed end-to-end on 10 December 2026 Asia/Dhaka.** DLR is observable at the HTTP edge but AppLink's gateway identity is not yet accepted by our auth (see [APPLINK_CALLBACK_DNS_BLOCKER.md](APPLINK_CALLBACK_DNS_BLOCKER.md)).

This is a pure evidence note. It records what happened and why. It does not describe production workflow and it does not authorize automatic SMS dispatch — `APPLINK_SMS_DISPATCH_ENABLED` is still unset.

## Timeline (UTC; Asia/Dhaka is UTC+6)

| When | Event |
|---|---|
| 2026-12-09 18:27:59 | First real MO from carrier peer `182.160.115.129` was received but rejected with `reason=dns_rejected`. Carrier gateway has no PTR record published. |
| 2026-12-09 18:59:19 | API image `sha256:3d29465b8e7c45f1ed47d55eaf7ed7c759c8e892020a8c208bc55d59ad38835e` deployed. Scoped `APPLINK_MO_DIAGNOSTIC_ALLOWED_SOURCE_IPS=["182.160.115.129"]` set alongside `APPLINK_MO_DIAGNOSTIC_CHALLENGE=bridge e74c03`. |
| 2026-12-09 19:05:51 | Second MO `orderfit bridge e74c03` accepted via scoped bypass. One `mobile.applink_webhook_event` row stored with `kind=sms_mo_diagnostic`, `idempotency_key=single`. |
| 2026-12-09 19:17 (approx) | One authorized read-only `getSubscriberChargingInfo` against the captured masked identifier. Result: `statusCode=S1000`, `destinationResponses` empty — the carrier recognizes the identifier, no subscription history exists for `APP_019222`. |
| 2026-12-09 19:28:50 | One authorized diagnostic MT via `client.send_sms(req, preserve_addresses=True)`. See results below. |
| 2026-12-09 19:28:52 | Handset `01974699334` received the message (operator confirmed in-session). |
| 2026-12-09 19:30:57 | AppLink POSTed one DLR from peer `182.160.115.129` to our `/applink/callbacks/sms/delivery-report/{token}`. Our auth rejected with `reason=token_rejected`: the DLR URL registered in the AppLink portal is not using the current secret. |
| 2026-12-09 19:35 (approx) | Diagnostic challenge and scoped bypass removed from `/opt/orderfit/runtime.env`. API container recreated. Strict FCrDNS restored for every callback. `mobile.applink_webhook_event` row retained for reference. |

## Carrier response for the diagnostic MT

Captured in the Session Manager command invocation `460719a7-e74e-4599-b5c5-44cb07cdbea3`:

- Top-level `statusCode` = **`S1000`** / `statusDetail` = "Request was successfully processed."
- Destination `statusCode` = **`S1000`** / `statusDetail` = "Request was successfully processed."
- One destination in `destinationResponses`.
- Destination echo matched the captured source address byte-for-byte (`preserve_addresses=True` kept all 100 characters of the opaque `tel:…` identifier verbatim).
- `requestId` = 16 chars, prefix `112100128051…`. `messageId` = 16 chars, prefix `112100128051…` (same digits as `requestId` for a single-destination send, consistent with AppLink's published sample).
- Elapsed 1,380 ms.
- Message body: `OrderFit SMS integration test successful.` — 41 chars, single GSM-7 part.
- No automatic retry.

## E1951 root cause

The earlier `sms/send` attempts to `tel:8801974699334` and `tel:+8801974699334` returned `E1951` because `APP_019222` on Banglalink expects the carrier-issued **masked opaque subscriber identifier**, not a cleartext MSISDN. Evidence:

- `getSubscriberChargingInfo` on the opaque identifier returned `S1000`.
- `sms/send` with the same opaque identifier (and `preserve_addresses=True`) returned `S1000`/`S1000` and the handset received the message.
- AppLink's `/docs/sms` status-code list does not include `E1951`; the code refers to the address-format class of errors per the historical error detail "Format of the address is invalid Or User Already UnRegistered."

The implication is architectural, not code-level: **for this application, the subscriber identifier is an opaque token issued per-subscriber-per-application via the MO callback. It is not derivable from the MSISDN.**

## Code changes shipped alongside this evidence

- `backend/orderfit_mobile/applink/models.py` — added `tel_addresses_equal(a, b)` that is tolerant of a leading `+` but preserves every other character.
- `backend/orderfit_mobile/services/applink_service.py` — `send_reserve_breach_alert` now calls `client.send_sms(req, preserve_addresses=True)` and compares echo via `tel_addresses_equal`. This lets a subscription row whose `subscriber_id` holds the opaque form round-trip through `/api/v1/applink/alerts/sms`. All existing invariants (consent, authorization, idempotency, rate limit, FCrDNS on callbacks) are unchanged.
- `backend/tests/test_opaque_subscriber.py` — focused unit tests. No Postgres, no network.

Nothing was changed about subscriptions, OTP, billing, USSD, CaaS, RDS, migrations, or the financial engine. The diagnostic-window bypass code remains in the image (dormant while both diagnostic env vars are unset); it is scheduled for removal once AppLink publishes PTR for their SMS gateway peer (see `APPLINK_CALLBACK_DNS_BLOCKER.md`).

## What is NOT yet done

- `mobile.applink_subscription` still has zero rows. No consented subscriber exists. `POST /api/v1/applink/alerts/sms` would still return `409 SUBSCRIBER_NOT_CONSENTED`. Subscription activation is out of scope for this turn and requires separate authorization.
- DLR is reaching us but is rejected at the URL token step. The portal's registered DLR URL must be re-pasted so it matches `APPLINK_CALLBACK_DELIVERY_REPORT_TOKEN` (API fingerprint `sha6=1b20cf`).
- Even after the DLR URL token is fixed, FCrDNS will reject AppLink's gateway. See the DNS blocker doc for the choices.
- `APPLINK_SMS_DISPATCH_ENABLED` stays unset. The background dispatcher does not fire.
- `APPLINK_SMS_PART_AMOUNT_BDT` stays unset. The STATUS-reply path and future tariff-gated sends remain off.
- `APPLINK_CANCELLATION_DISPATCH_ENABLED` stays unset.

## Audit records

On-host append-only log of operator diagnostic SMS attempts:

```
/opt/orderfit/operator-sms-attempts.jsonl
```

The first live send's AUTHORIZED and RESULT lines could not be written at the time of the send: the one-off container runs as UID 10001 and the file's initial owner was root, which gave a `PermissionError`. The ownership is now corrected (see cleanup section below) and a retroactive JSONL record has been appended using the output of command `460719a7-e74e-4599-b5c5-44cb07cdbea3`. The Session Manager command record (CloudWatch, 30-day retention) remains the primary on-our-side record; AppLink's `requestId 112100128051…` is the carrier-side primary record.

## Cleanup done after this milestone

- Removed `APPLINK_MO_DIAGNOSTIC_CHALLENGE` and `APPLINK_MO_DIAGNOSTIC_ALLOWED_SOURCE_IPS` from `/opt/orderfit/runtime.env`. Backup at `/opt/orderfit/runtime.env.before-restore-strict`.
- Recreated `orderfit-api-1` with strict FCrDNS. All callback endpoints now enforce forward-confirmed reverse DNS.
- Audit file ownership normalised so future operator-diagnostic MTs can write records. The file is append-only JSONL; one record per phase (AUTHORIZED, RESULT).
