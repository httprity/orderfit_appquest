---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AppLink complete release readiness

Verdict: **NOT READY**.

The callback, subscription, and plan-screen work is in the local branch and the targeted tests passed. Production is still the previous image and database. Do not deploy, restart, migrate, change environment variables, call AppLink, send SMS, or charge until the blockers below are cleared.

Checked at about 6:13 PM Asia/Dhaka on 8 December 2026. Neon was read at about 5:55 PM Asia/Dhaka the same day. No production write was made.

## Preserved work

| Commit | Where it stands |
| --- | --- |
| `57474fa` | Present. It is the recorded main base. |
| `2506dee` | Applied. The exported patch of `2506dee2377599c3f02d07a7e982f886c2f303ea` is commit `959a6ff` on this branch. The original object is not the parent of `6880b2f`; `git am` replayed it on top of `765d351`. |
| `789582d`, `0636df7` | Present on `cursor/applink-subscription-verify-31bf` and on this branch. They were not rewritten. |
| `0b589f5` | Subscription verification. A callback or a carrier status still does not prove handset ownership. |

This branch is `cursor/applink-callback-readiness-8b6b`, created from `0636df7`. SSM was not repeated. The verified role is `orderfit-sydney-ssm`. The running API image is `orderfit-mobile-api:sydney`, digest `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e`.

At about 6:35 PM Asia/Dhaka on 8 December 2026 the exported patch was applied with `git am`. `6880b2f` and `765d351` remain below `959a6ff`. The patch was not rewritten from memory. After `applink_link_verified_subscription` returns `LINKED`, an observed charge of exactly `1.39 BDT` stores amount `1.39` and frequency `daily` on that row. Any other observed amount leaves the stored plan unchanged. A carrier status without that ownership proof still creates no subscription. OTP signup still uses the configured terms and stays `APPLINK_PRICE_TBD` while those terms are `TBD` monthly. Direct SMS returns `409 APPLINK_UNAVAILABLE` before any carrier call when migration `0036` is absent.

## Callback authentication

New module: `backend/orderfit_mobile/applink/callback_auth.py`.

- The peer is `request.client.host` after Uvicorn's trusted proxy. The app does not read `X-Forwarded-For`, `X-Real-IP`, `Host`, or `Origin`.
- Production Uvicorn already uses `--proxy-headers --forwarded-allow-ips 172.28.0.10`. Caddy is that proxy. A header sent by anyone else is ignored.
- Reverse DNS must return `applink.com.bd` or a real subdomain. The forward lookup of that name must include the connecting IP. Names such as `evilapplink.com.bd` and `applink.com.bd.evil.com` are rejected. Lookup timeout is 2 seconds. Results are cached. Tests inject a fake resolver and do not query live DNS.
- Three separate 256-bit hex secrets: `APPLINK_CALLBACK_SMS_MO_TOKEN`, `APPLINK_CALLBACK_SUBSCRIPTION_TOKEN`, and `APPLINK_CALLBACK_DELIVERY_REPORT_TOKEN`. Comparison is SHA-256 then `compare_digest`. A missing, short, or wrong secret fails closed.
- The existing source allow-list and the subscription password check both remain. An empty allow-list still rejects.
- Tokenless legacy paths acknowledge and do not process: `/applink/callbacks/sms/mo`, `/applink/callbacks/sms/delivery-report`, and `/applink/callbacks/subscription/notification`.
- USSD and CaaS acknowledge with reason `ussd_disabled` or `caas_disabled`. They do not send a menu and do not settle a charge.
- Logs redact token-shaped path segments, including httpx request lines. Passwords, OTP, `referenceNo`, and `requestCorrelator` stay out of the application log.
- STOP on the token path still requires durable storage and calls `mobile.applink_request_opt_out`. Without a database it returns 503, not a processed acknowledgement.
- `UNREGISTERED` calls new `mobile.applink_note_unregistered` (migration `0038`). That moves one matching active subscription to `CANCEL_PENDING` and does not invent an SMS destination. An in-app cancellation that is already pending is left to the existing worker. Neither path creates a subscription.
- Replay stays on `mobile.record_applink_webhook`. The subscription key includes subscriber, status, and timestamp. A callback cannot link a number.

Safe acknowledgement body remains `{"statusCode":"S1000","statusDetail":"SUCCESS"}` with HTTP 200. That tells AppLink not to retry. It does not mean the event granted access.

## Subscription verification and price

Unchanged ownership rule: `applink_link_verified_subscription` returns `LINKED` only when this owner already proved the handset with a PIN. Carrier `REGISTERED` or `TRIAL`, a charging-info row, or a callback is not that proof. The verify route still reads charging info only. It does not send a subscription, OTP, SMS, or CaaS debit.

The OTP signup gate still returns `409 APPLINK_PRICE_TBD` while the configured amount is `TBD` or the frequency is not one of `daily`, `weekly`, or `monthly`. That gate was not changed by `959a6ff`.

BDT 1.39 per day, including tax, is stored on a linked row only after ownership proof and only when the observed charge is exactly `1.39 BDT`. A different last charge does not set the frequency. The production environment was not changed, and OTP for a new signup stays closed while the configured amount is `TBD`.

## Plan screen

The link-number screen has a "check existing subscription" action in Bengali and English. It calls the existing verify API. It tells the owner that a handset PIN is still required. In mock mode the action returns `APPLINK_POSSESSION_REQUIRED` and does not pretend the number is linked.

The plan screen shows that SMS alerts are off unless SMS send is configured and the SMS MO callback token is configured. No other screen and no financial calculation was redesigned.

`npm run typecheck` passed. ESLint passed on the touched mobile files.

## Neon production, read only

Project `shy-dew-55615502`, branch `br-odd-mountain-bitcs98e`, database `orderfit_mobile`.

| Check | Result |
| --- | --- |
| `alembic_version` | `0035_merge_apparel` only |
| `mobile.applink_subscription_check` | absent, so `0037` is not applied |
| `mobile.applink_sms_command` and `mobile.applink_sms_attempt` | absent, so `0036` is not applied |
| `mobile.applink_note_unregistered` | absent, so `0038` is not applied |

Snapshot `snap-polished-rain-bimt2m1i` (`pre-0035-migration`) still exists. It was created at 6:12 AM Asia/Dhaka on 6 December 2026 and expires at 6:11 AM Asia/Dhaka on 20 December 2026. It is a snapshot from before `0035`, not a copy of today's data. It was not deleted. A new snapshot was not created. The earlier create attempt returned HTTP 422 because the snapshot quota was full. Creating one would require freeing quota or a plan change, and freeing quota would mean deleting a snapshot, which is not allowed here.

Disposable test databases ran `alembic upgrade heads`, which applies both `0036` and `0038` (and therefore `0037`) only on those containers. That command must not be used on Neon.

## Tests

DNS and AppLink were mocked. No live carrier call was made. Assertions were not weakened: empty allow-lists still fail closed, a foreign peer is still ignored, secrets stay out of logs, an authenticated STOP without a database is still 503, and a CaaS callback now leaves the charge unpaid.

| Run | Result |
| --- | --- |
| `test_mobile_postgres.py`, `test_callback_auth.py`, `test_applink.py`, `test_applink_smoke.py`, `test_openapi_contract.py`, `test_subscription_verification.py` | 82 passed, 3 failed in 1053.74 seconds |
| Those 3 retried alone | 3 passed in 104.46 seconds. Each failure was `DATABASE_UNAVAILABLE` on an order or cash route during the long run, and each passed on a fresh database. |
| `test_sms_alert.py` | 8 passed |
| `test_pro_sms.py` | 1 passed |
| `test_pro_activation.py` cancellation cases after `0038` | 5 passed in 216.85 seconds |
| `test_subscription_verification.py`, `test_subscription_0037_only.py`, `test_sms_alert.py` after `959a6ff` | 12 passed, 1 sign-in `DATABASE_UNAVAILABLE` in 242.34 seconds. That one test passed alone in 48.42 seconds. |
| `test_pro_activation.py` full file before `0038` | 9 passed and 4 failed. The 4 failures were the cancellation cases above, caused by an extra unsubscribe SMS, and they passed after `0038`. |
| Ruff on the callback files before `959a6ff` | passed |
| Ruff on `test_subscription_0037_only.py` | The exported patch has line-length findings. They were left as applied. |
| Mobile `tsc --noEmit` after `959a6ff` | passed |

`test_subscription_0037_only.py` came in with `959a6ff`. It upgrades a disposable database to `0037_mobile_subscription_check` by name, so `0036` stays absent. That command was not run against Neon.

## Deploy and rollback commands

These commands are not authorized to run now. They are the sequence for a later approval window.

1. Keep the current image available before building another one:

```text
docker image inspect orderfit-mobile-api:sydney --format "{{.Id}}"
```

The inspected value on the host is `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e`. There is no second local API image. Tag that digest and do not delete it:

```text
docker tag orderfit-mobile-api:sydney orderfit-mobile-api:before-callback-auth
```

2. Take a new Neon snapshot of `br-odd-mountain-bitcs98e` only after the quota allows a snapshot without deleting `snap-polished-rain-bimt2m1i`. If that still returns 422, stop. Do not migrate.

3. From `backend/`, against the migration role, with `ORDERFIT_MOBILE_MIGRATION_URL` set only in that shell and `sslmode=verify-full`:

```text
python -m alembic upgrade 0038_mobile_unregistered_note
```

That applies `0037_mobile_subscription_check` and then `0038`. It does not apply `0036_mobile_sms_command`. Do not run `alembic upgrade head` or `alembic upgrade heads`.

4. Generate three 256-bit secrets outside the repo and outside the logs. Put them only in the host environment as the three `APPLINK_CALLBACK_*_TOKEN` names. Do not print them. Leave `ORDERFIT_MOBILE_MIGRATION_URL` unset on the API container.

5. Register these URL shapes with AppLink, substituting the secrets only in the provider console:

```text
https://54.206.191.253.sslip.io/applink/callbacks/sms/mo/<secret>
https://54.206.191.253.sslip.io/applink/callbacks/subscription/notification/<secret>
https://54.206.191.253.sslip.io/applink/callbacks/sms/delivery-report/<secret>
```

6. Build and start the new API image only after the snapshot and the named migration succeed. Keep Caddy's reverse proxy and Uvicorn's `--forwarded-allow-ips 172.28.0.10`. Confirm `/health` and `/ready` return 200. Then, and only if commercial terms are approved in the same window, set `APPLINK_SUBSCRIPTION_AMOUNT_BDT=1.39` and `APPLINK_SUBSCRIPTION_FREQUENCY=daily`.

Rollback, if the new process fails before traffic is switched, is to run the tagged previous image again:

```text
docker tag orderfit-mobile-api:before-callback-auth orderfit-mobile-api:sydney
```

Then recreate the API container with the compose file already on the host. Do not delete the digest above. Database rollback of `0038` is `python -m alembic downgrade 0037_mobile_subscription_check` only if no later data depends on the new function. Do not downgrade `0037` in the same step. Do not touch `0036`.

## Message for AppLink support

OrderFit will answer callback posts with HTTP 200 and `statusCode` `S1000` when the event is accepted or safely ignored. Please retry only when that acknowledgement is absent. A `503` means OrderFit could not store the event; please retry later.

Please register only the three secret URL paths above. Requests without the matching secret are acknowledged and discarded. USSD and CaaS notification URLs must stay unused. OrderFit does not treat a subscription status or a callback as proof that a person holds the handset. Linking an already active shortcode still requires the owner to finish the handset PIN in the app. `STOP` and `UNREGISTERED` turn the local plan off. They do not create a subscription. Duplicate notices for the same subscriber, status, and timestamp are ignored.

## Blockers

1. Neon production is still `0035_merge_apparel`. `0037` and `0038` are not applied. `0036` must stay unapplied. `alembic upgrade head` is still ambiguous.
2. There is no snapshot of the current production data. The only snapshot is the pre-`0035` snapshot, and the quota blocked a new one. Do not delete the existing snapshot to make room.
3. The Sydney container is still digest `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e`. This branch is not that image. There is no second image to roll back to until the current digest is tagged.
4. The three callback secrets are not in the host environment, and AppLink has not been given the secret URLs. Until then every callback fails closed, which is intentional.
5. Production OTP terms are still unset, so a new signup stays closed. A linked handset stores BDT 1.39 daily only after ownership proof and only when the observed charge is exactly 1.39 BDT. That code is not in the running image.
6. An already subscribed handset still cannot be attached until that owner completes PIN verification. AppLink has not confirmed another possession proof.
7. Direct SSH from this PC is still closed. SSM and browser Instance Connect are the recovery paths. `authorized_keys` has one `ssh-ed25519` line. The exposed RSA pem is not that key. Do not remove the `ssh-ed25519` line until a replacement has logged in.
8. The original object `2506dee2377599c3f02d07a7e982f886c2f303ea` was not in this repository. Its exported patch is now `959a6ff`. Callback authentication from `6880b2f` is still in the history.
