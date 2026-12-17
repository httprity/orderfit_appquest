# Defensive security review

The review covered the current mobile API, the Expo web session model, release
configuration, tenant SQL and the existing financial and provider boundaries.
Verification used local synthetic accounts and a disposable restricted PostgreSQL
role. Account recovery mail went to a test-only mailbox.

## Controls changed

- Recovery requires verified email. Enrollment requires a recent session and
  current password. Public requests acknowledge eligible, ineligible and
  per-address throttled accounts uniformly. A bounded worker handles delivery.
- Reset links use a cryptographically random identifier and a dedicated
  HMAC key. PostgreSQL stores digests. Expiration and single consumption are
  enforced under transaction locks. Password hashing uses Argon2id. Reset
  revokes old sessions and step-up grants and queues a change notice.
- Search binds normalized values as SQL parameters and escapes wildcard
  metacharacters. Read endpoints retain current membership checks and RLS.
  Uvicorn removes query values and redacts callback path tokens in access logs.
- Carrier, AI, rate quote and recovery-email transports refuse redirects and
  keep credentials on the configured endpoints.
- API responses under `/api/v1` use `Cache-Control: no-store`. The checked-in
  web host configuration includes CSP, a no-referrer policy and framing
  restrictions. The runtime database credential remains separate from migration
  credentials and Neon targets require verified TLS.
- Browser sessions now use an `HttpOnly`, `Secure`, host-only cookie with the
  `__Host-` prefix in hosted mode. Vercel proxies `/api/*` on the web origin,
  so the cookie remains first-party. The web API never returns the bearer secret.
  A separate HMAC-derived CSRF token stays in memory, cookie-authenticated
  requests must come from an allow-listed origin (or same-origin Fetch Metadata),
  and writes require the CSRF header. Native clients retain Bearer sessions.
  The web build removes the old JavaScript-readable token key during upgrade.

[Mobile account recovery contract](docs/contracts/mobile-account-recovery-v1.md)
[OWASP Forgot Password Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html)
[OWASP Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)

Bandit returned no high-severity findings. It flagged standard-library
provider requests, retry jitter and SQL that composes trusted fragments.
Search values and cursor inputs are bound parameters.

## Remaining release risks

| Severity | Risk | Release criterion |
|---|---|---|
| High | Cookie and CSRF behavior has local browser and PostgreSQL evidence, but the actual HTTPS host, proxy and origin configuration have not been exercised. | Verify the Vercel `/api` rewrite, `__Host-orderfit_session` flags, exact CORS origin, CSRF rejection, refresh, revocation, proxy logging and CSP on the release host. |
| High | The current hosted egress allow-list, mail sender and database restore have no release-candidate verification. | Verify the restricted runtime role, recovery sender and database restore before enabling recovery mail. Keep live Applink separately gated until provider approval and end-to-end acceptance. |
| Medium | Substring search endpoints remain tenant-authorized but can scan the large end of the measured tenant distribution. | Measure selective and common terms and concurrency in a representative staging environment before selecting a further index or admission control. |

Applink OTP remains subscription-related. Signup, sign-in and account recovery
use the application's own account stores and never require carrier OTP.
Commercial execution retains sandbox mode and human approval.
