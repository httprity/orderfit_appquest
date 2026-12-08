---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AppLink SMS release readiness

Verdict: **SMS NOT READY**.

Direct SMS, its callbacks, and migration `0040` are ready to review in this branch. Production is still the previous image and database. Do not deploy, migrate, restart, change environment variables, call AppLink, or send an SMS until the blockers below are cleared.

Checked again at about 11:27 PM Asia/Dhaka on 8 December 2026, from commit `591d3a8`. This recheck is commit `5a5621a`. Subscription, OTP, pricing, USSD, CaaS, and RDS were not changed. Nothing was pushed.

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
| `mobile.applink_delivery_report` and the delivery functions | `0029_mobile_pro_sms`, already under `0035`; `0040` replaces the two function bodies |
| `mobile.applink_sms_command`, `mobile.applink_sms_attempt`, and their functions | `0036_mobile_sms_command` |

`0037`, `0038`, and `0039` are not required for SMS. The disposable database upgraded only to `0040` still sent one mocked SMS, stored a `DELIVRD` report, and left verify and the subscription notice closed.

## What 0036 and 0040 do

`0036_mobile_sms_command` is the sibling of `0037`. `0040_mobile_sms_delivery_keep` follows `0036` only. A named upgrade to `0040_mobile_sms_delivery_keep` applies `0036` and then `0040`. It leaves `0037`, `0038`, and `0039` unapplied.

`0036` records the command as `PENDING` before the carrier call. The same idempotency key replays the stored result. A different message for that key is `409 IDEMPOTENCY_CONFLICT`. A timeout or lost response becomes `UNKNOWN` and is not sent again. Consent requires a `REGISTERED` or `TRIAL` subscriber with `consented_at` already stored. The rate function allows 5 attempts per user per 10 minutes and 20 per business per hour, then returns `429 APPLINK_RATE_LIMIT`. The client timeout is the configured `timeout_seconds` (default 15, and startup rejects a value outside 0 to 60).

`0040` keeps a direct-SMS delivery report with the send. The alert cleanup used to delete a report older than one day unless an alert row had the same id. `0040` also keeps a report whose id is on `mobile.applink_sms_log` or `mobile.applink_sms_command`, and copies that status onto the MT log row. A later `ACCEPTED` or `UNKNOWN` does not replace a final status. `E1951` still never reaches that function.

The published send response has a top-level `requestId` and a per-recipient `messageId`. The sample uses the same digits for both. The delivery report's correlator is `requestId`, described as the id of the original send. OrderFit stores `result.requestId`. It does not store `messageId`. A disposable case returned `requestId` `request-id-kept` and `messageId` `message-id-ignored` for the same accepted recipient. The log and the `DELIVRD` report followed `request-id-kept`. A report posted with the message id did not attach to that log row.

The recipient check stays exact. The echoed destination, after `to_tel_address`, must equal the consented subscriber. A response whose address was `tel:88019XXXXX376` was `502 APPLINK_REJECTED` even though its status was `S1000`. The stored command id was `request-id-masked`, not the message id, the command stayed `REJECTED`, and the replay did not send a second time. A masked value is not accepted as the recipient.

Process start does not send SMS. The background loop no longer calls `dispatch_alert`. An alert leaves only when that function is called explicitly, and a status reply leaves only after an MO `STATUS`. `test_process_start_does_not_send_sms` ran one loop pass and recorded no send.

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

Branch `br-green-hall-bisoamu1`, name `orderfit-backup-20261208`, was read again. It is `ready`, parent `br-odd-mountain-bitcs98e`, parent LSN `0/3488B68`, parent time 10:06 PM Asia/Dhaka on 8 December 2026, `init_source` `parent-data`, `written_data_bytes` 0. Its `alembic_version` is `0035_merge_apparel`. Production's `alembic_version` is the same. The backup has no `mobile.applink_sms_command`, no `mobile.applink_subscription_check`, and no `mobile.applink_note_unregistered(text, text)`. Snapshot `snap-polished-rain-bimt2m1i` (`pre-0035-migration`) is still present. It was created at 6:12 AM Asia/Dhaka on 6 December 2026 and expires at 6:11 AM Asia/Dhaka on 20 December 2026. It was not deleted. No production row was written. No new branch was created.

## Tests

Disposable Docker Postgres `postgres:17-alpine` only. No Neon write. No live carrier call. Assertions were not weakened.

This turn, disposable Docker Postgres only: `20 passed, 1 failed` in 259.84 seconds. The failure was `test_sms_rate_limit_is_per_user_and_business` at sign-in, HTTP 503 `DATABASE_UNAVAILABLE`, before the rate-limit assertion. The same two tests, the new correlation case and the rate-limit case, were run again: `2 passed` in 106.41 seconds. No assertion was changed.

The 20 passing tests were:

- `tests/test_sms_autostart.py` — process start does not call the alert sender
- `tests/test_sms_0036_only.py` — named upgrade to `0040`, with `0037`–`0039` absent
- `tests/test_sms_alert.py` except the one sign-in 503, including `requestId` versus `messageId` and the masked-address rejection
- `tests/test_pro_sms.py` — an explicit `dispatch_alert` still correlates `DELIVRD` to `DELIVERED`
- `tests/test_callback_auth.py` and `test_empty_allowlist_accepts_fcrdns_and_secret`

`python -m ruff check` passed on the reconciler and `tests/test_sms_autostart.py`. The earlier 27-pass run, including the financial reference file, remains the previous turn's result. It was not repeated.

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

7. Start the new API image only after the named migration has succeeded and Caddy no longer stores `request.uri`. Keep `--proxy-headers --forwarded-allow-ips 172.28.0.10`. Confirm `/health` and `/ready` return 200. Starting the process does not send an SMS. An alert is sent only by an explicit call, and a status reply is sent only after an MO `STATUS`.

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

1. MT: one reserve-breach alert from an owner session for a business that already has that consented subscriber. Expect one provider `requestId`, `accepted` true, and `delivery_confirmed` false. Store that `requestId`. Do not treat `messageId` as the correlator when it differs. The outbound address is `tel:` and digits, with `deliveryStatusRequest` `1`. If the echoed address is masked and is not the consented subscriber, the command stays rejected and is not sent again.
2. MO: one `STATUS` to the shortcode. Expect HTTP 200 and `S1000`, one status reply, and no charge.
3. DLR: one report for that same `requestId`. Its status becomes the stored status on `mobile.applink_delivery_report` and on the MT log row. A report whose status is `E1951`, including request IDs `1120616450566402` and `1120616570597670` if they appear, stays unresolved and is not `DELIVERED`.

Stop there. Do not run OTP, a new subscription, a cancel, a charge, or an eligibility bypass.

## Blockers

1. Neon production was read again at about 11:20 PM Asia/Dhaka and is still `0035_merge_apparel`. `0036` and `0040` are not applied. The SMS upgrade is the named revision `0040_mobile_sms_delivery_keep`.
2. The Sydney container is still the digest recorded at 10:14 PM Asia/Dhaka, and the callback token names were absent. This branch is not that image. This turn did not open the container.
3. Caddy logs `request.uri`. The app filter redacts token-shaped paths in Uvicorn and httpx. The proxy file does not. The MO and DLR secrets must not be registered until that field is removed.
4. `E1951` has no published meaning. Request IDs `1120616450566402` and `1120616570597670` are not in the stored reports or the production SMS tables, so the address form and `statusDetail` for each id were not restored. The catalog says to escalate with the `requestId` and not to retry.
5. AppLink has not said whether an HTTP 503 is retried for SMS MO or the delivery report, how many times, or on what interval.
