---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AppLink SMS release readiness

Verdict: **SMS NOT READY**.

Direct SMS, its callbacks, and migration `0040` are ready to review in this branch. Production is still the previous image and database. Do not deploy, migrate, restart, change environment variables, call AppLink, or send an SMS until the blockers below are cleared.

Checked again at about 1:40 AM Asia/Dhaka on 9 December 2026, from commit `5a5621a`. The behavior change in this note is commit `f2a1c8d`. Subscription, OTP, pricing, USSD, CaaS, and RDS were not changed. The egress check, the Neon backup read, and the Caddy log inspection were not repeated. Nothing was pushed.

This note reuses [docs/APPLINK_COMPLETE_RELEASE_READINESS.md](APPLINK_COMPLETE_RELEASE_READINESS.md). Subscription development, OTP, pricing, account linking, USSD, CaaS, and RDS stay paused.

## Contracts

Confirmed from `.agents/skills/applink/references/02-sms.md`, `07-callbacks.md`, and `node tools/applink.mjs show` for `sms-send`, `sms-mo`, and `sms-dlr`.

| Flow | Direction | Contract in this branch |
| --- | --- | --- |
| MT | App to handset | `POST https://api.applink.com.bd/sms/send`. Body is JSON `version` `1.0`, `applicationId`, `password`, `message`, and `destinationAddresses` as an array. Direct SMS sets `deliveryStatusRequest` to `1` and omits `sourceAddress`. `S1000` on the request and the single destination is acceptance only when the echoed address equals the consented subscriber. The same `S1000` with an address that cannot be confirmed is `UNKNOWN`, not a rejection, and it is not sent again. Both a safe `requestId` and a safe `messageId` are stored. The correlator remains `requestId`. |
| MO | Handset to app | AppLink `POST`s `version`, `applicationId`, `sourceAddress`, `message`, `requestId`, and `encoding`. OrderFit dedupes on `requestId`. `STOP`, `UNSUB`, and `OFF` record a local opt-out and an MO event. `STATUS` from a reply address records an MO event and can send the existing status reply. Any other text is acknowledged and not stored. |
| DLR | Platform to app | AppLink `POST`s `destinationAddress`, `timeStamp`, `requestId`, and `deliveryStatus`. There is no `applicationId` in the published payload. OrderFit accepts `DELIVERED`, `EXPIRED`, `DELETED`, `UNDELIVERABLE`, `ACCEPTED`, `UNKNOWN`, `REJECTED`, and the short forms `DELIVRD`, `UNDELIV`, `ACCEPTD`, `REJECTD`. |

The acknowledgement for an accepted or ignored MO or DLR is HTTP 200 and `{"statusCode":"S1000","statusDetail":"Success"}`. A storage failure is HTTP 503 and `E1603`. The callback notes say a 4xx or 5xx makes the platform retry, and they also say not to assume a 5xx is retried for that callback type. Retry count, interval, and whether MO and DLR retry independently are unspecified.

`destinationAddresses` is normalised by `to_tel_address` to `tel:` plus digits, with a leading `+` removed. The published SMS sample uses `tel:+880...`. The skill says to send the form without `+`, and to try the `+` form only when the send returns `E1325`.

## E1951

`node tools/applink.mjs code E1951` returns: unknown, not in the published list, retry no, escalate to AppLink support with the `requestId`. It is absent from the SMS send status list and from the delivery-status enum. The `+` retry instruction is written for `E1325`. It does not define `E1951`.

The request IDs named for this evidence are `1120616450566402` and `1120616570597670`. They are not in this checkout, the project store, GitHub code, or GitHub issues. A read of production `mobile.applink_delivery_report`, `mobile.applink_sms_log`, and `mobile.applink_alert` returned no row for either id. The earlier note said both a `tel:880` form and a `tel:+880` form failed. It did not record which request ID used which form, or a `statusDetail`. Those details are not restored. No meaning is assigned.

The handler returns before storage, so `E1951` is not written as `DELIVERED`. The disposable test posted `E1951` after a real `DELIVRD` and the stored status stayed `DELIVERED`. A second report whose only status was `E1951` created no delivered row.

## Callback authentication

Unchanged from the branch, and covered again by `test_callback_auth.py` and `test_empty_allowlist_accepts_fcrdns_and_secret`:

- The peer is `request.client.host` after Uvicorn `--proxy-headers --forwarded-allow-ips 172.28.0.10`. Caddy is that proxy. `X-Forwarded-For`, `Host`, and `Origin` are not authentication.
- Reverse DNS must be `applink.com.bd` or a real subdomain, and the forward lookup must include the peer. Timeout is 2 seconds.
- SMS MO and the delivery report use separate 256-bit secrets, `APPLINK_CALLBACK_SMS_MO_TOKEN` and `APPLINK_CALLBACK_DELIVERY_REPORT_TOKEN`. Comparison is SHA-256 then `compare_digest`.
- An empty static allow-list does not reject a request that already passed forward-confirmed DNS and the matching secret. A non-empty list still requires membership.
- Legacy tokenless MO and DLR paths acknowledge and discard. USSD and CaaS stay disabled.
- The log filter is on `uvicorn`, `uvicorn.access`, `uvicorn.error`, `httpx`, and `httpcore`. The tests did not print a token.

The subscription notification route is unchanged. It still requires its own secret, the subscription password, and the same DNS check. This work does not add a confirmation SMS or another carrier call.

## Revision dependencies

`python` reading the Alembic script directory, without upgrading a database, printed two heads: `0039_mobile_unregistered_local` and `0040_mobile_sms_delivery_keep`.

The SMS chain is:

```text
0035_merge_apparel
  down_revision: 0031_apparel and 0034_mobile_accepted_schedule
  -> 0036_mobile_sms_command
       -> 0040_mobile_sms_delivery_keep
```

`0037_mobile_subscription_check` also descends from `0035_merge_apparel`. `0038_mobile_unregistered_note` follows `0037`. `0039_mobile_unregistered_local` follows `0038`. None of those three is an ancestor of `0036` or `0040`.

Production is at `0035_merge_apparel`, so the SMS delta is `0036` and then `0040`. Direct SMS, MO, and DLR use these objects:

| Object | Revision already required |
| --- | --- |
| `mobile.applink_sms_log`, `record_applink_sms_event`, `record_applink_webhook` | `0021_mobile_applink`, already under `0035` |
| `mobile.applink_request_opt_out` for an MO `STOP` | `0028_mobile_pro_cancellation`, already under `0035` |
| `mobile.applink_delivery_report` and the delivery functions | `0029_mobile_pro_sms`, already under `0035`; `0040` replaces the two function bodies and adds `message_id` plus `applink_sms_delivery_target` |
| `mobile.applink_sms_command`, `mobile.applink_sms_attempt`, and their functions | `0036_mobile_sms_command` |

`0037`, `0038`, and `0039` are not required for SMS. The disposable database upgraded only to `0040` still sent one mocked SMS, stored a `DELIVRD` report, and left verify and the subscription notice closed.

## What 0036 and 0040 do

`0036_mobile_sms_command` is the sibling of `0037`. `0040_mobile_sms_delivery_keep` follows `0036` only. A named upgrade to `0040_mobile_sms_delivery_keep` applies `0036` and then `0040`. It leaves `0037`, `0038`, and `0039` unapplied.

`0036` records the command as `PENDING` before the carrier call. The same idempotency key replays the stored result. A different message for that key is `409 IDEMPOTENCY_CONFLICT`. A timeout or lost response becomes `UNKNOWN` and is not sent again. Consent requires a `REGISTERED` or `TRIAL` subscriber with `consented_at` already stored. The rate function allows 5 attempts per user per 10 minutes and 20 per business per hour, then returns `429 APPLINK_RATE_LIMIT`. The client timeout is the configured `timeout_seconds` (default 15, and startup rejects a value outside 0 to 60).

`0040` keeps a direct-SMS delivery report with the send. The alert cleanup used to delete a report older than one day unless an alert row had the same id. `0040` also keeps a report whose id is on `mobile.applink_sms_log` or `mobile.applink_sms_command`, and copies that status onto the MT log row. A later `ACCEPTED` or `UNKNOWN` does not replace a final status. `E1951` still never reaches that function.

The published send response has a top-level `requestId` and a per-recipient `messageId`. The sample uses the same digits for both. The published delivery report says `requestId` ties the report to the original send. It does not say that a provider puts `messageId` in that field. OrderFit stores both when each value is safe: length 1 to 200, no whitespace, and not a `tel:` address. The command correlator remains `requestId`. `messageId` is an additional stored token. It is not a second send.

`0040` adds `message_id` on `mobile.applink_sms_command` and `mobile.applink_sms_delivery_target(text, text)`. A delivery report attaches only when that function returns a request id. No matching command returns the report's own id, which keeps the alert path. More than one command, or a missing stored request id, attaches nothing. A destination that is missing or not equal to the stored subscriber attaches nothing, including a masked address. One match whose destination equals the stored subscriber returns that command's `requestId`, so a report that names the message id still updates the one log row. A second report for the same request id stays one row. A later final status can replace an earlier final status under the existing conflict rule. That replacement is not a second send. Whether a live provider puts `messageId` in the report's `requestId` field was not observed.

A response that is `S1000` on the request and on the single destination, with a storable `requestId`, but whose echoed address is not the consented subscriber, is stored as `UNKNOWN`. The HTTP result is 503 `APPLINK_UNKNOWN`: "The carrier accepted an address that could not be confirmed. This request will not be sent again." No `applink_sms_log` row is inserted. Replay of that key does not call the carrier. A destination that is not `S1000` stays `REJECTED` and 502 `APPLINK_REJECTED`. The disposable case used request id `request-id-kept` and message id `message-id-ignored` for a confirmed recipient. Both were stored. A `DELIVRD` posted with the message id and the same subscriber became one `DELIVERED` report on `request-id-kept`. A later `UNDELIV` for that message id with address `tel:88019XXXXX376` did not change it. The masked `S1000` case stored `request-id-masked` and `message-id-masked` as `UNKNOWN`, made one carrier call, and wrote no SMS log row.

Process start does not send financial SMS. `ApplinkSettings.sms_dispatch_enabled` defaults to false, from `APPLINK_SMS_DISPATCH_ENABLED`. The background loop calls `dispatch_alert` only when that flag is true and SMS send is a secure endpoint. Leave the variable unset during deployment. A later approved test can set it to true and then set it back to false. A status reply still leaves only after an MO `STATUS`. The unit test ran one pass with the flag false and recorded no send, then one pass with the flag true and recorded one send.

## MO persistence and STOP

`STOP`, `UNSUB`, and `OFF` match as a whole message, with an optional `orderfit` prefix, ignoring case and surrounding space. A matching MO claims the webhook, calls the existing `mobile.applink_request_opt_out`, and records an MO event. The stored webhook payload is `{}`. The message text is not stored. A duplicate `requestId` is not claimed twice. This does not add a carrier Unregister. The SMS skill says those words should be honoured by Unregister. The local opt-out is the honouring step in this SMS release. The existing cancellation worker is unchanged and was not expanded. Subscription cancellation stays paused.

`STATUS` from a reply address claims the webhook with `{"command":"STATUS"}`, records an MO event with the masked address and no message body, and can send the existing status reply when SMS send is a secure endpoint. A duplicate `requestId` is acknowledged and not claimed again. Any other text is acknowledged, logged as an unsupported command, and not persisted. A storage failure on `STOP` or `STATUS` returns HTTP 503 and `E1603`.

## Consented test path

A carrier subscription without a local row is not a send. `POST /api/v1/applink/alerts/sms` reads `mobile.applink_subscription` for the caller's business. The row must exist, the state must be `REGISTERED` or `TRIAL`, and `subscriber_id` must be present. Otherwise the response is 409 `SUBSCRIBER_NOT_CONSENTED` and the carrier is not called. The caller must already be the business owner or risk officer. This check was not bypassed. No consent row was created. The diagnostic below was not run. It uses the API on the existing Sydney host, which already holds the AppLink client. It stops unless that local row is already present. Do not insert a subscription, do not call `api.applink.com.bd` directly, and do not set `APPLINK_SMS_DISPATCH_ENABLED`.

1. Read the local row for the approved test business. If there is no `REGISTERED` or `TRIAL` row with a `subscriber_id`, stop.
2. Sign in as that business's owner. Do not print the session token.
3. `POST` one message to `https://54.206.191.253.sslip.io/api/v1/applink/alerts/sms` with a new `Idempotency-Key` and header `X-Business-Id`. Expect one `requestId`, `accepted` true, and `delivery_confirmed` false only when the echoed address equals the stored subscriber. If the response is 409 `SUBSCRIBER_NOT_CONSENTED`, stop. If it is 503 `APPLINK_UNKNOWN` because the address could not be confirmed, do not retry.
4. Send one `STATUS` from that handset to the shortcode. Expect HTTP 200 and `S1000`, one stored MO event, and one status reply.
5. Wait for one DLR. Confirm one row in `mobile.applink_delivery_report` for the stored `requestId`, and the same status on the MT log. A report whose destination does not equal the stored subscriber must not change that row.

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

Session Manager on `i-03d3a54237b893c02` ran `curl -fsS --max-time 15 https://checkip.amazonaws.com` again at about 11:15 PM Asia/Dhaka. The output was `54.206.191.253`. That host is the check-ip service. No AppLink host was called.

The container was not opened again. The 10:14 PM Asia/Dhaka inspection still stands: image digest `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e`, and the three callback token names absent on `orderfit-api-1`. The app redaction filter remains on `uvicorn`, `uvicorn.access`, `uvicorn.error`, `httpx`, and `httpcore`, and it replaces a hex path segment of 32 or more characters. Caddy's `/data/access.log` still includes `request.uri` until the filter in the release steps is applied. Secret URLs stay unregistered until that field is removed.

## Backup

Branch `br-green-hall-bisoamu1`, name `orderfit-backup-20261208`, is the backup read at about 11:20 PM Asia/Dhaka on 8 December 2026. That read was not repeated. It was `ready`, parent `br-odd-mountain-bitcs98e`, parent LSN `0/3488B68`, parent time 10:06 PM Asia/Dhaka on 8 December 2026, `init_source` `parent-data`, `written_data_bytes` 0. Its `alembic_version` is `0035_merge_apparel`. Production's `alembic_version` is the same. The backup has no `mobile.applink_sms_command`, no `mobile.applink_subscription_check`, and no `mobile.applink_note_unregistered(text, text)`. Snapshot `snap-polished-rain-bimt2m1i` (`pre-0035-migration`) is still present. It was created at 6:12 AM Asia/Dhaka on 6 December 2026 and expires at 6:11 AM Asia/Dhaka on 20 December 2026. It was not deleted. No production row was written. No new branch was created.

## Tests

Disposable Docker Postgres `postgres:17-alpine` only. No Neon write. No live carrier call. Assertions were not weakened.

This turn, from `backend/`:

- `python -m pytest tests/test_sms_autostart.py -q --tb=short` — `2 passed` in 4.34 seconds. No Docker. One pass left the dispatch flag off and recorded no send. One pass turned the flag on and recorded one send. `STOP`, `UNSUB`, `OFF`, and `STATUS` matching, and rejection of a `tel:` or spaced message id, passed in the same file.
- `ORDERFIT_MOBILE_TEST_DOCKER=1 python -m pytest tests/test_sms_alert.py tests/test_sms_0036_only.py tests/test_pro_sms.py -q --tb=line` — `11 passed` in 269.66 seconds. That is 9 tests in `test_sms_alert.py`, 1 in `test_sms_0036_only.py`, and 1 in `test_pro_sms.py`. The masked `S1000` case expects 503 `APPLINK_UNKNOWN` and state `UNKNOWN`. The message id with a matching subscriber stays one `DELIVERED` row. A masked destination does not replace it. The named upgrade still stops at `0040`. An explicit `dispatch_alert` still correlates `DELIVRD` to `DELIVERED`.

`python -m ruff check` passed on `tests/test_sms_autostart.py`, `orderfit_mobile/applink/config.py`, `orderfit_mobile/applink/callbacks.py`, and `orderfit_mobile/services/pro_reconciliation.py`. `orderfit_mobile/services/applink_service.py` still has three pre-existing lines over 100 characters, at lines 130, 222, and 263. Those lines were not part of this edit and were not reformatted. The earlier 20-pass run, its one sign-in 503, the retry of 2, and the earlier 27-pass run were not repeated.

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

That applies `0036_mobile_sms_command` and `0040_mobile_sms_delivery_keep`. It leaves `0037`, `0038`, and `0039` unapplied. The production command is this named revision. Do not run `alembic upgrade head` or `alembic upgrade heads`. `head` is ambiguous while two heads exist, and `heads` would also apply `0037` through `0039`.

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

7. Start the new API image only after the named migration has succeeded and Caddy no longer stores `request.uri`. Keep `--proxy-headers --forwarded-allow-ips 172.28.0.10`. Do not set `APPLINK_SMS_DISPATCH_ENABLED`. Confirm `/health` and `/ready` return 200. Starting the process does not send an SMS while that flag stays at its default, false. A status reply is sent only after an MO `STATUS`.

The callback registration is step 5 and then step 6, in that order. Validate the Caddy file before reload. Register only the two placeholder shapes after `request.uri` is removed. Leave the subscription notification URL unregistered. Do not put a real secret in a command transcript, a log, or this note.

A later approved test, separate from this deploy, may set `APPLINK_SMS_DISPATCH_ENABLED=true` on the API for one window and then set it back to false. That switch was not used here. The one MT, one MO, and one DLR check is the consented test path above. It was not executed.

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

Not executed. The one controlled MT, MO, and DLR check is the consented test path above. Use it only when the local `REGISTERED` or `TRIAL` row already exists. A missing local row stops the test at 409 `SUBSCRIBER_NOT_CONSENTED`. An unconfirmed `S1000` address stays `UNKNOWN` and is not retried. A report whose status is `E1951`, including request IDs `1120616450566402` and `1120616570597670` if they appear, stays unresolved and is not `DELIVERED`. Do not print the callback secrets or the full handset number. Do not run OTP, a new subscription, a cancel, a charge, or an eligibility bypass.

## Blockers

1. The last production read, at about 11:20 PM Asia/Dhaka on 8 December 2026, showed `0035_merge_apparel`. It was not repeated. `0036` and `0040` are not applied. The SMS upgrade is the named revision `0040_mobile_sms_delivery_keep`.
2. The Sydney container is still the digest recorded at 10:14 PM Asia/Dhaka, and the callback token names were absent. This branch is not that image. The container was not opened again.
3. Caddy logs `request.uri`. The app filter redacts token-shaped paths in Uvicorn and httpx. The proxy file does not. The MO and DLR secrets must not be registered until that field is removed.
4. `E1951` has no published meaning. Request IDs `1120616450566402` and `1120616570597670` are not in the stored reports or the production SMS tables, so the address form and `statusDetail` for each id were not restored. The catalog says to escalate with the `requestId` and not to retry.
5. AppLink has not said whether an HTTP 503 is retried for SMS MO or the delivery report, how many times, or on what interval.
