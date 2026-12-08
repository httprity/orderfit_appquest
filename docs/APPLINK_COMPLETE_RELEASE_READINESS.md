---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AppLink complete release readiness

Verdict: **NOT READY**.

The callback, subscription, and plan-screen work is in the local branch and the targeted tests passed. Production is still the previous image and database. Do not deploy, restart, migrate, change environment variables, call AppLink, send SMS, or charge until the blockers below are cleared.

Checked at about 6:13 PM Asia/Dhaka on 8 December 2026, and again at about 9:31 PM Asia/Dhaka the same day. Neon was read again at about 9:29 PM Asia/Dhaka. No production write was made. The later code changes are described under "Recheck". Production is still not this branch.

## Preserved work

| Commit | Where it stands |
| --- | --- |
| `57474fa` | Present. It is the recorded main base. |
| `2506dee` | Applied. The exported patch of `2506dee2377599c3f02d07a7e982f886c2f303ea` is commit `959a6ff` on this branch. The original object is not the parent of `6880b2f`; `git am` replayed it on top of `765d351`. |
| `789582d`, `0636df7` | Present on `cursor/applink-subscription-verify-31bf` and on this branch. They were not rewritten. |
| `0b589f5` | Subscription verification. A callback or a carrier status still does not prove handset ownership. |

This branch is `cursor/applink-callback-readiness-8b6b`, created from `0636df7`. SSM was not repeated. The verified role is `orderfit-sydney-ssm`. The running API image is `orderfit-mobile-api:sydney`, digest `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e`.

At about 6:35 PM Asia/Dhaka on 8 December 2026 the exported patch was applied with `git am`. `6880b2f` and `765d351` remain below `959a6ff`. The patch was not rewritten from memory. `959a6ff` stored amount `1.39` and frequency `daily` only when the observed charge was exactly `1.39 BDT`. That inference is no longer the commercial price. See "Recheck". A carrier status without ownership proof still creates no subscription. OTP signup still uses the configured terms and stays `APPLINK_PRICE_TBD` while those terms are `TBD` monthly. Direct SMS returns `409 APPLINK_UNAVAILABLE` before any carrier call when migration `0036` is absent.

## Callback authentication

New module: `backend/orderfit_mobile/applink/callback_auth.py`.

- The peer is `request.client.host` after Uvicorn's trusted proxy. The app does not read `X-Forwarded-For`, `X-Real-IP`, `Host`, or `Origin`.
- Production Uvicorn already uses `--proxy-headers --forwarded-allow-ips 172.28.0.10`. Caddy is that proxy. A header sent by anyone else is ignored.
- Reverse DNS must return `applink.com.bd` or a real subdomain. The forward lookup of that name must include the connecting IP. Names such as `evilapplink.com.bd` and `applink.com.bd.evil.com` are rejected. Lookup timeout is 2 seconds. Results are cached. Tests inject a fake resolver and do not query live DNS.
- Three separate 256-bit hex secrets: `APPLINK_CALLBACK_SMS_MO_TOKEN`, `APPLINK_CALLBACK_SUBSCRIPTION_TOKEN`, and `APPLINK_CALLBACK_DELIVERY_REPORT_TOKEN`. Comparison is SHA-256 then `compare_digest`. A missing, short, or wrong secret fails closed.
- The subscription password check remains. A non-empty source allow-list still rejects a peer that is absent. An empty allow-list does not add a second rejection after forward-confirmed reverse DNS and the matching secret. A bad token, a bad DNS result, a missing password, a legacy route, USSD, and CaaS still fail closed. The peer is still the trusted Caddy connection, not a forwarding header.
- Tokenless legacy paths acknowledge and do not process: `/applink/callbacks/sms/mo`, `/applink/callbacks/sms/delivery-report`, and `/applink/callbacks/subscription/notification`.
- USSD and CaaS acknowledge with reason `ussd_disabled` or `caas_disabled`. They do not send a menu and do not settle a charge.
- Logs redact token-shaped path segments, including httpx request lines. Passwords, OTP, `referenceNo`, and `requestCorrelator` stay out of the application log.
- STOP on the token path still requires durable storage and calls `mobile.applink_request_opt_out`. Without a database it returns 503, not a processed acknowledgement.
- `0038` moved a matching active subscription to `CANCEL_PENDING`. `0039_mobile_unregistered_local` replaces that function. An authenticated `UNREGISTERED` now sets the local state to `UNREGISTERED`, clears the cancel claim, and does not leave `CANCEL_PENDING`, so the cancellation worker does not call the carrier again. It does not invent an SMS destination and it does not create a subscription. A later stored notice for the same subscriber blocks an older `UNREGISTERED`. The same subscriber, status, and timestamp is still one webhook key.
- Replay stays on `mobile.record_applink_webhook`. The subscription key includes subscriber, status, and timestamp. A callback cannot link a number.

The acknowledgement body is `{"statusCode":"S1000","statusDetail":"Success"}` with HTTP 200. That matches the published callback contract. It does not mean the event granted access. A storage failure returns HTTP 503. See "Provider behaviour that is not specified".

## Subscription verification and price

Unchanged ownership rule: `applink_link_verified_subscription` returns `LINKED` only when this owner already proved the handset with a PIN. Carrier `REGISTERED` or `TRIAL`, a charging-info row, or a callback is not that proof. The verify route still reads charging info only. It does not send a subscription, OTP, SMS, or CaaS debit.

The OTP signup gate still returns `409 APPLINK_PRICE_TBD` while the configured amount is `TBD` or the frequency is not one of `daily`, `weekly`, or `monthly`. That gate was not changed by `959a6ff`.

The approved commercial price is BDT 1.39 per day, including tax. After `applink_link_verified_subscription` returns `LINKED`, the row stores that price and frequency `daily`. `lastChargedAmount` is kept as an observation and does not set the amount or the frequency. An observed `2.00 BDT` still stores `1.39` daily, not `2.00`. The production environment was not changed. OTP for a new signup stays `409 APPLINK_PRICE_TBD` while the configured amount is `TBD`.

## Plan screen

The link-number screen has a check for an existing shortcode subscription in Bengali and English. The live API path still calls verify and still requires the handset PIN. A carrier status alone does not link the number, and the verify call does not send a second charge. Mock mode shows the approved BDT 1.39 daily plan locally and does not call AppLink.

The plan screen shows that SMS alerts are off unless SMS send is configured and the SMS MO callback token is configured. No other screen and no financial calculation was redesigned.

`npm run typecheck` passed. ESLint passed on the touched mobile files.

## Neon production, read only

Project `shy-dew-55615502`, branch `br-odd-mountain-bitcs98e`, database `orderfit_mobile`.

| Check | Result |
| --- | --- |
| `alembic_version` | `0035_merge_apparel` only |
| `mobile.applink_subscription_check` | absent, so `0037` is not applied |
| `mobile.applink_sms_command` and `mobile.applink_sms_attempt` | absent, so `0036` is not applied |
| `mobile.applink_note_unregistered(text, text)` | absent, so `0039` is not applied |

Rechecked at about 9:29 PM Asia/Dhaka on 8 December 2026. The production branch is still `0035_merge_apparel`. `0036`, `0037`, and `0039` are absent. History retention is 21600 seconds, which is 6 hours, so it is not a backup of the current database. The project is on the free plan and has 4 branches of a 10-branch limit: `production`, `orderfit-migrate-0035`, `orderfit-sms-stage2-test`, and `orderfit-0037-readiness`. None of those branches was created, reset, or deleted in this recheck.

Snapshot `snap-polished-rain-bimt2m1i` (`pre-0035-migration`) still exists. It was created at 6:12 AM Asia/Dhaka on 6 December 2026 and expires at 6:11 AM Asia/Dhaka on 20 December 2026. It is a snapshot from before `0035`, not a copy of today's data. It was not deleted. A new snapshot was not created. The earlier create attempt returned HTTP 422 because the snapshot quota was full.

The backup that does not delete that snapshot and does not move the database to RDS is a new Neon branch from `br-odd-mountain-bitcs98e`. The branch limit has room. That branch was not created in this run, because creating it is a control-plane write. A later approval can create it, confirm the copy, and only then consider a named migration. Do not delete `snap-polished-rain-bimt2m1i` to free snapshot quota.

The shared disposable fixture `mobile_database_at_revision("heads")` applies both current heads, which are now `0036` and `0039`. That fixture was not used for the `0037` and `0039` checks below. Those checks named the revision. `alembic upgrade head` and `alembic upgrade heads` must not be used on Neon.

## Tests

DNS and AppLink were mocked. No live carrier call was made. Assertions were not weakened. A foreign peer, a bad token, a bad password, a non-empty allow-list miss, a legacy route, USSD, and CaaS still fail closed. An empty allow-list plus valid forward-confirmed DNS and the matching secret now reaches storage. Secrets stay out of logs. An authenticated STOP without a database is still 503. A CaaS callback leaves the charge unpaid. `E1951` is not a delivery status.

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
| `test_applink.py` and `test_callback_auth.py` after the empty-allow-list change | 24 passed in 30.28 seconds |
| `test_subscription_0037_only.py`, `test_unregistered_0039_only.py`, `test_subscription_verification.py` | 6 passed in 102.65 seconds. The first upgrades only to `0037`. The second upgrades only to `0039`. Neither applies `0036` and neither uses `alembic upgrade head`. The full `test_pro_activation.py` file was not re-run after `0039`. |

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
python -m alembic upgrade 0039_mobile_unregistered_local
```

That applies `0037_mobile_subscription_check`, then `0038`, then `0039`. It does not apply `0036_mobile_sms_command`. Do not run `alembic upgrade head` or `alembic upgrade heads`. Stopping at `0038` would leave `UNREGISTERED` as `CANCEL_PENDING`, which the worker can send to the carrier again.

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

OrderFit answers an accepted or safely ignored callback with HTTP 200 and `{"statusCode":"S1000","statusDetail":"Success"}`. Please confirm, for SMS MO, the delivery report, and the subscriber notification separately, whether a missing acknowledgement or an HTTP 503 is retried, how many times, and on what interval. That retry behaviour is not specified beyond the local integration notes, and those notes say not to assume a 5xx is retried.

Please register only the three secret URL paths above. Requests without the matching secret are acknowledged and discarded. USSD and CaaS notification URLs must stay unused. OrderFit does not treat a subscription status or a callback as proof that a person holds the handset. Linking an already active shortcode still requires the owner to finish the handset PIN in the app. `STOP` and `UNREGISTERED` turn the local plan off. They do not create a subscription. Duplicate notices for the same subscriber, status, and timestamp are ignored.

## Recheck at 9:31 PM Asia/Dhaka on 8 December 2026

This recheck is commit `c15cf9f`. `982a849`, `959a6ff`, `765d351`, and `6880b2f` remain below it. Nothing was pushed and `main` was not changed.

SSM was not set up again. `describe-instance-information` showed the node Online, agent `3.3.4793.0`, last ping 9:25 PM Asia/Dhaka. The exposed RSA pem was not read.

Outbound traffic was checked with `curl https://checkip.amazonaws.com` through Session Manager on `i-03d3a54237b893c02`. The answer was `54.206.191.253`, which is the attached EIP `eipalloc-0652ba54aec6cd205`. That host is not AppLink and not Vercel. No AppLink, SMS, OTP, charge, registration, or cancellation call was made.

Token redaction is the filter already covered by `test_callback_auth.py`. The unit run did not print a token. The three callback token names are absent in the running container.

`E1951` does not appear in the SMS delivery-status list (`DELIVERED`, `EXPIRED`, `DELETED`, `UNDELIVERABLE`, `ACCEPTED`, `UNKNOWN`, `REJECTED`, or the short SMPP spellings). A report with that code is not stored as delivered. It stays unresolved.

## Provider behaviour that is not specified

The local AppLink callback notes say: respond HTTP 200 with `S1000` and `Success` before doing the work; dedupe a subscriber notification on subscriber, status, and timestamp; return `S1000` for a payload you reject; a 4xx or 5xx makes the platform retry, except that a 5xx is appropriate when the database is down only if that callback type is actually retried. The same notes say not to assume the retry. They do not state the retry count, the interval, or whether SMS MO, the delivery report, and the subscriber notification retry independently. OrderFit still writes the accepted event before the acknowledgement, so a crash after a durable write is safe if the provider retries, and a crash after an early acknowledgement would lose the event. That trade-off is intentional. Whether AppLink retries the 503 is the open question for support.

## Blockers

1. Neon production is still `0035_merge_apparel`. `0037`, `0038`, and `0039` are not applied. `0036` must stay unapplied. `alembic upgrade head` is still ambiguous because `0036` and `0039` are separate heads.
2. There is no snapshot of the current production data. The only snapshot is the pre-`0035` snapshot, and the earlier create returned HTTP 422. Do not delete that snapshot. A Neon branch from production would be the non-RDS copy, and it was not created in this run.
3. The Sydney container is still digest `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e`. This branch is not that image. There is no second image to roll back to until the current digest is tagged.
4. The three callback secrets are not in the host environment, and AppLink has not been given the secret URLs. Until then every callback fails closed, which is intentional.
5. Production OTP terms are still unset, so a new signup stays closed. After this branch is deployed, a linked handset stores the approved BDT 1.39 daily price once ownership is proved. `lastChargedAmount` does not set that price. This code is not in the running image. The three callback token names are absent on `orderfit-api-1`. That check printed only `set` or `absent`.
6. An already subscribed handset still cannot be attached until that owner completes PIN verification. AppLink has not confirmed another possession proof.
7. Direct SSH from this PC is still closed. SSM and browser Instance Connect are the recovery paths. `authorized_keys` has one `ssh-ed25519` line. The exposed RSA pem is not that key. Do not remove the `ssh-ed25519` line until a replacement has logged in.
8. The original object `2506dee2377599c3f02d07a7e982f886c2f303ea` was not in this repository. Its exported patch is now `959a6ff`. Callback authentication from `6880b2f` is still in the history.
