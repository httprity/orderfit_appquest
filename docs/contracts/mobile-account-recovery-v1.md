# Mobile account recovery

The Expo web and native clients use the mobile Bearer API. The older
[account-access contract](account-access-v1.md) describes the retired cookie API,
including its separate passkey and invitation flows. The mobile API carries no
passkey state, so this contract covers password accounts and recovery email only.

All paths below use `/api/v1/auth`. Writes accept a UUID `Idempotency-Key`.
`lang` is `en` or `bn`. Responses use `Cache-Control: no-store`.

| Action | Request | Response |
| --- | --- | --- |
| `GET /email-verification` | Bearer | `200 {"verified":false}` |
| `POST /email-verification/request` | Bearer, `{"password":"current password","lang":"en"}` | `202 {"status":"accepted"}` |
| `POST /email-verification/confirm` | Bearer, `{"token":"<43 base64url characters>"}` | `204` |
| `POST /password-reset/request` | `{"email":"owner@example.test","lang":"en"}` | `202 {"status":"accepted"}` for existing, unverified, missing and per-address-throttled accounts |
| `POST /password-reset/confirm` | `{"token":"<43 base64url characters>","password":"new passphrase with spaces","password_confirmation":"new passphrase with spaces"}` | `204` and prior sessions revoked |

All accounts start unverified. Enrollment requires a current password from a
session issued within five minutes. Verification requires a signed-in session
for the same user and an explicit confirmation. Tokens expire after 24 hours
for verification and 30 minutes for reset. Only a verified address on the account
can receive recovery mail. A reset atomically consumes the token, revokes
Bearer sessions and their step-up grants, invalidates other account links, and
queues a password-change notification. The user signs in again after recovery.
New recovery passwords need 15 or more characters and at most 1024 UTF-8 bytes.

Public errors use the mobile error envelope. Invalid or mismatched fields return
`422 INVALID_INPUT`. An invalid, expired, used or wrong-account link returns
`400 RECOVERY_LINK_INVALID` or `400 VERIFICATION_LINK_INVALID`. Stale
verification sessions return `403 REAUTHENTICATION_REQUIRED`. Coarse throttling
returns `429 AUTH_RATE_LIMIT` with `Retry-After`. Disabled recovery returns
`503 ACCOUNT_EMAIL_UNAVAILABLE` uniformly, before looking up an account.

The service enqueues reset requests before account lookup. A PostgreSQL-backed
worker decides eligibility and delivers through a configured Resend adapter
using a stable provider idempotency key. Requests with the same key and
recipient reuse the admission outcome. A successful confirmation can be
retried with its original key and body for 24 hours. Tokens are derived using
HMAC-SHA256, a cryptographically random job ID and a dedicated server secret.
The database stores only a digest of each token. This permits bounded outbox
retries without parking a plaintext or decryptable token in the database.
Delivery uses trusted, configured origin URLs with tokens in URL fragments.

See the [backend deployment notes](../../backend/README.md) for configuration,
expiry, local mail tests and recovery.
