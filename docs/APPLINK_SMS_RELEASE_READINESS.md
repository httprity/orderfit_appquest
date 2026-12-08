---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AppLink SMS release readiness

Verdict: **SMS NOT READY**.

Direct SMS, its callbacks, and migration `0040` are ready to review in this branch. Production is still the previous image and database. Do not deploy, migrate, restart, change environment variables, call AppLink, or send an SMS until the blockers below are cleared.

Checked at about 10:42 PM Asia/Dhaka on 8 December 2026. The SMS fix and this note are commit `591d3a8`. The subscription confirmation-text change was discarded before this work. Existing subscription commits, including `c15cf9f`, stay as they are. Nothing was pushed.

This note reuses [docs/APPLINK_COMPLETE_RELEASE_READINESS.md](APPLINK_COMPLETE_RELEASE_READINESS.md). Subscription development, OTP, pricing, account linking, USSD, CaaS, and RDS stay paused.

## Contracts

Confirmed from `.agents/skills/applink/references/02-sms.md`, `07-callbacks.md`, and `node tools/applink.mjs show` for `sms-send`, `sms-mo`, and `sms-dlr`.

| Flow | Direction | Contract in this branch |
| --- | --- | --- |
| MT | App to handset | `POST https://api.applink.com.bd/sms/send`. Body is JSON `version` `1.0`, `applicationId`, `password`, `message`, and `destinationAddresses` as an array. Direct SMS sets `deliveryStatusRequest` to `1` and omits `sourceAddress`. Success is `S1000` on the request and on the single destination, with the echoed address equal to the consented subscriber. The stored `requestId` is the DLR key. |
| MO | Handset to app | AppLink `POST`s `version`, `applicationId`, `sourceAddress`, `message`, `requestId`, and `encoding`. OrderFit dedupes on `requestId`. `STATUS` from a reply address can send the existing status reply. Any other non-STOP text is acknowledged and ignored. |
| DLR | Platform to app | AppLink `POST`s `destinationAddress`, `timeStamp`, `requestId`, and `deliveryStatus`. There is no `applicationId` in the published payload. OrderFit accepts `DELIVERED`, `EXPIRED`, `DELETED`, `UNDELIVERABLE`, `ACCEPTED`, `UNKNOWN`, `REJECTED`, and the short forms `DELIVRD`, `UNDELIV`, `ACCEPTD`, `REJECTD`. |

The acknowledgement for an accepted or ignored MO or DLR is HTTP 200 and `{"statusCode":"S1000","statusDetail":"Success"}`. A storage failure is HTTP 503 and `E1603`. The callback notes say a 4xx or 5xx makes the platform retry, and they also say not to assume a 5xx is retried for that callback type. Retry count, interval, and whether MO and DLR retry independently are unspecified.

`destinationAddresses` is normalised by `to_tel_address` to `tel:` plus digits, with a leading `+` removed. The published SMS sample uses `tel:+880...`. The skill says to send the form without `+`, and to try the `+` form only when the send returns `E1325`.

## E1951

`node tools/applink.mjs code E1951` returns: unknown, not in the published list, retry no, escalate to AppLink support with the `requestId`. It is absent from the SMS send status list and from the delivery-status enum. The `+` retry instruction is written for `E1325`. It does not define `E1951`.

The existing evidence for this code is that a send addressed `tel:880...` and a send addressed `tel:+880...` both failed. This checkout does not contain those provider response bodies. No meaning is assigned here. The handler returns before storage, so `E1951` is not written as `DELIVERED`. The disposable test posted `E1951` after a real `DELIVRD` and the stored status stayed `DELIVERED`; a second report whose only status was `E1951` created no delivered row.

## Callback authentication

Unchanged from the branch, and covered again by `test_callback_auth.py` and `test_empty_allowlist_accepts_fcrdns_and_secret`:

- The peer is `request.client.host` after Uvicorn `--proxy-headers --forwarded-allow-ips 172.28.0.10`. Caddy is that proxy. `X-Forwarded-For`, `Host`, and `Origin` are not authentication.
- Reverse DNS must be `applink.com.bd` or a real subdomain, and the forward lookup must include the peer. Timeout is 2 seconds.
- SMS MO and the delivery report use separate 256-bit secrets, `APPLINK_CALLBACK_SMS_MO_TOKEN` and `APPLINK_CALLBACK_DELIVERY_REPORT_TOKEN`. Comparison is SHA-256 then `compare_digest`.
- An empty static allow-list does not reject a request that already passed forward-confirmed DNS and the matching secret. A non-empty list still requires membership.
- Legacy tokenless MO and DLR paths acknowledge and discard. USSD and CaaS stay disabled.
- The log filter is on `uvicorn`, `uvicorn.access`, `uvicorn.error`, `httpx`, and `httpcore`. The tests did not print a token.

The subscription notification route is unchanged. It still requires its own secret, the subscription password, and the same DNS check. This work does not add a confirmation SMS or another carrier call.

## What 0036 and 0040 do

`0036_mobile_sms_command` is the sibling of `0037`. `0040_mobile_sms_delivery_keep` follows `0036` only. A named upgrade to `0040_mobile_sms_delivery_keep` applies `0036` and then `0040`. It leaves `0037`, `0038`, and `0039` unapplied.

`0036` records the command as `PENDING` before the carrier call. The same idempotency key replays the stored result. A different message for that key is `409 IDEMPOTENCY_CONFLICT`. A timeout or lost response becomes `UNKNOWN` and is not sent again. Consent requires a `REGISTERED` or `TRIAL` subscriber with `consented_at` already stored. The rate function allows 5 attempts per user per 10 minutes and 20 per business per hour, then returns `429 APPLINK_RATE_LIMIT`. The client timeout is the configured `timeout_seconds` (default 15, and startup rejects a value outside 0 to 60).

`0040` is the SMS defect fixed in this pass. A delivery report was stored only in `mobile.applink_delivery_report`. The alert cleanup deleted a report older than one day unless an alert row had the same `requestId`. A direct SMS id lives on `mobile.applink_sms_log` and `mobile.applink_sms_command`, so that cleanup could drop the only copy of the report. `0040` keeps a report that matches either of those tables, and copies the stored delivery status onto the MT log row. A later `ACCEPTED` or `UNKNOWN` does not replace a final status. `E1951` still never reaches that function.

## 0037, 0038, and 0039 can stay unapplied

Yes, for an SMS-only release. The routes that need them stay closed:

| Route | Without the later revision | Evidence on the disposable database |
| --- | --- | --- |
| `POST /api/v1/applink/alerts/sms` and the command list | Available once `0036` is present | One mocked send, one replay, one `429`, no second carrier body |
| `POST /api/v1/applink/subscription/verify` | Needs `mobile.applink_subscription_check` from `0037` | HTTP 503 `DATABASE_UNAVAILABLE`. The mock gained no `subscription-charging-info` call |
| `POST /applink/callbacks/subscription/notification/{token}` | Needs `mobile.applink_note_unregistered(text, text)` from `0039` | HTTP 503. The local row stayed `REGISTERED`. The mock gained no `subscription-send`, `otp-request`, or `caas-debit` |
| OTP, USSD, CaaS | Paused | No new OTP, menu, or charge was added |

An authenticated `UNREGISTERED` notice therefore does not grant access and does not cancel at the carrier while `0039` is absent. It returns 503 because the function is missing. That handler was not expanded.

## Egress

Session Manager on `i-03d3a54237b893c02` ran `curl -fsS --max-time 15 https://checkip.amazonaws.com` at about 10:42 PM Asia/Dhaka. The output was `54.206.191.253`. That host is the check-ip service. No AppLink host was called.

The last container inspection remains the one in the complete readiness note, at about 10:14 PM Asia/Dhaka: image digest `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e`, and the three callback token names absent on `orderfit-api-1`. This turn did not open the container again. Neon was not queried again. The last read of production and of backup branch `br-green-hall-bisoamu1` was `0035_merge_apparel`.

## Tests

Disposable Docker Postgres `postgres:17-alpine` only. No Neon write. No live carrier call. Assertions were not weakened.

`27 passed` in 134.66 seconds:

- `tests/test_sms_0036_only.py` — named upgrade to `0040`, with `0037`–`0039` absent
- `tests/test_sms_alert.py` — idempotency, rejection, timeout, partial acceptance, rate limit, consent, host check, concurrency
- `tests/test_pro_sms.py` — alert DLR correlation, including `DELIVRD` stored as `DELIVERED`
- `tests/test_callback_auth.py` and `test_empty_allowlist_accepts_fcrdns_and_secret`
- `tests/test_engine_compute.py` — financial reference cases

`python -m ruff check` passed on the new migration and the new test.

## SMS-only release steps

Run these only in an approved window. They were not run here.

1. Confirm backup branch `br-green-hall-bisoamu1` (`orderfit-backup-20261208`) is still present and still reads `0035_merge_apparel`. Keep snapshot `snap-polished-rain-bimt2m1i`. Do not delete either. Do not create an RDS instance.

2. Tag the running image, then build the replacement without switching traffic:

```text
docker tag orderfit-mobile-api:sydney orderfit-mobile-api:before-sms
```

3. From `backend/`, with `ORDERFIT_MOBILE_MIGRATION_URL` set only in that shell and `sslmode=verify-full`:

```text
python -m alembic upgrade 0040_mobile_sms_delivery_keep
```

That applies `0036_mobile_sms_command` and `0040_mobile_sms_delivery_keep`. It leaves `0037`, `0038`, and `0039` unapplied. The production command is this named revision. `alembic upgrade head` is ambiguous while two heads exist.

4. Generate two 256-bit secrets outside the repo and outside the logs. Set only `APPLINK_CALLBACK_SMS_MO_TOKEN` and `APPLINK_CALLBACK_DELIVERY_REPORT_TOKEN` on the API. Leave `ORDERFIT_MOBILE_MIGRATION_URL` unset on the API container.

5. Remove `request.uri` from the Caddy JSON log before any secret URL is registered. Validate, and reload only after validation succeeds:

```text
format filter {
    wrap json
    fields {
        request>uri delete
    }
}
```

```text
docker exec orderfit-caddy-1 caddy validate --config /opt/orderfit/Caddyfile
```

6. Register only these two shapes, substituting the secrets in the AppLink console:

```text
https://54.206.191.253.sslip.io/applink/callbacks/sms/mo/<secret>
https://54.206.191.253.sslip.io/applink/callbacks/sms/delivery-report/<secret>
```

Leave the subscription notification URL unregistered for this release. Leave USSD and CaaS unused.

7. Start the new API image only after the named migration has succeeded and Caddy no longer stores `request.uri`. Keep `--proxy-headers --forwarded-allow-ips 172.28.0.10`. Confirm `/health` and `/ready` return 200.

Rollback before traffic switches: run the tagged previous image again.

```text
docker tag orderfit-mobile-api:before-sms orderfit-mobile-api:sydney
```

Database rollback, only while the new SMS rows can be discarded and the backup branch is still present:

```text
python -m alembic downgrade 0035_merge_apparel
```

That removes `0040` and `0036`. It does not move `0037`. To keep `0036` and restore the previous delivery functions only:

```text
python -m alembic downgrade 0036_mobile_sms_command
```

## Live test plan

Not executed. Use the existing eligible test number only. Send one message. Do not print the callback secrets or the full handset number.

1. MT: one reserve-breach alert from an owner session for a business that already has that consented subscriber. Expect one provider `requestId`, `accepted` true, and `delivery_confirmed` false. The outbound address is `tel:` and digits, with `deliveryStatusRequest` `1`.
2. MO: one `STATUS` and one unrelated word to the shortcode. Expect HTTP 200 and `S1000`. A repeated `requestId` stays one event. Expect no charge and no new subscription.
3. DLR: the report for that `requestId` becomes the stored status on `mobile.applink_delivery_report` and on the MT log row. A report whose status is `E1951` stays unresolved and is not `DELIVERED`.

Stop there. Do not run OTP, a new subscription, a cancel, a charge, or an eligibility bypass.

## Blockers

1. Neon production is still `0035_merge_apparel` on the last read. `0036` and `0040` are not applied. The SMS upgrade has to be the named revision `0040_mobile_sms_delivery_keep`.
2. The Sydney container is still the digest recorded at 10:14 PM Asia/Dhaka, and the callback token names were absent. This branch is not that image.
3. Caddy logs `request.uri`. The MO and DLR secrets must not be registered until that field is removed.
4. `E1951` has no published meaning. Both the `tel:880` form and the `tel:+880` form failed in the existing evidence. The catalog says to escalate with the `requestId` and not to retry. A live send stays blocked until AppLink identifies that code.
5. AppLink has not said whether an HTTP 503 is retried for SMS MO or the delivery report, how many times, or on what interval.
