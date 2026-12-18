# EC2 release and recovery

The checked-in client currently defaults to the EC2 API behind Caddy. Read the
[AWS access record](../archive/applink/AWS-ACCESS-VERIFICATION.md) for the prior Sydney host
verification. The [Render Blueprint](render.md) remains an alternate deployment.
Confirm which image and host are serving traffic before a release.

## Prepare the release

1. Record the previous API image digest, web artifact, and database migration
   revision. Confirm the Neon restore window and rehearse restore to a disposable
   branch with the appropriate roles. Retain the old image and web artifact.
2. Build the API image from `backend/` and identify it by commit and image digest.
   Build the web artifact with `npm ci` and `npx expo export --platform web` from
   `mobile/`. Set `EXPO_PUBLIC_DATA_MODE=live` and leave
   `EXPO_PUBLIC_API_URL` unset in the web build. The Vercel rewrite at
   `mobile/vercel.json` sends same-origin `/api/*` requests to the API. This keeps
   the browser session first-party and avoids third-party-cookie restrictions.
   Native builds continue to use the approved HTTPS API URL.
3. Configure the runtime environment from the sanitized [backend template](../../backend/.env.example).
   Use the dedicated `orderfit_mobile` database with `mobile_runtime`, verified
   TLS, and the exact HTTPS browser origin in `ORDERFIT_MOBILE_CORS_ORIGINS`. Keep
   the migration URL in the operator environment only. Keep live Applink and
   account mail disabled unless their separate release checks have passed.
   Set `ORDERFIT_MOBILE_WEB_SESSION_CSRF_KEY` to an independently generated
   32-byte random hex secret in the host secret store. Browser sessions use the
   Vercel host's Secure, HttpOnly `__Host-` cookie through the `/api` proxy;
   native clients retain Bearer sessions. Never add this signing key to the Expo
   build environment.
4. Keep Caddy as the TLS boundary. Publish the API only on the private listener
   used by Caddy. Set trusted forwarding addresses to the actual reverse proxy
   and redact callback paths containing tokens from access logs. The static web
   host needs a fallback to `index.html` for app routes, direct static asset
   serving, and preserved URL fragments for the account recovery links.

## Apply and verify

Run the migration from an authorized operator shell with the direct Neon host,
`mobile_migrator`, and `sslmode=verify-full`. Check `alembic current` against the
approved pre-release revision before applying the named target.
Rehearse both revisions on a restore branch and plan a short write maintenance
window if the index builds in `0043_mobile_search` contend with writes at the
hosted dataset size. The index builds participate in the migration transaction.

```sh
cd backend
uv sync --locked
uv run --locked alembic current
uv run --locked alembic upgrade 0045_merge_mobile_heads
uv run --locked alembic current
unset ORDERFIT_MOBILE_MIGRATION_URL
```

Roll out the recorded API image and the web artifact for the same revision.
Require HTTP 200 from `/health` and `/ready`, then verify browser sign-in,
tenant-scoped list/search, and a disposable or designated synthetic read-only
journey. Measure application-to-database latency on the deployed path. Sydney
EC2 and a Singapore Neon endpoint add a network round trip for every database
statement. Consider region alignment when measurements and provider
allow-listing justify a separate infrastructure change.

## Restore service

If a release fails after the additive migrations, restore the previous image
and web artifact first. Keep the new schema while the prior application remains
compatible. Disable account mail delivery if recovery is the failing surface.
Use a disposable restore branch to confirm recovery before any production
database restore. A production restore requires an explicit cutover plan and
reconciliation of writes accepted after the selected restore point.

If a migration fails, preserve its output and inspect the recorded revision
before retrying. For schema repair, prefer a forward migration. Rehearse any
downgrade on a disposable clone first. Downgrading account recovery removes
its pending tokens, delivery state, and account verification evidence.

See the [Neon backup and restore guide](https://neon.com/docs/introduction/branch-restore)
and [AWS deployment rollback guidance](https://docs.aws.amazon.com/wellarchitected/latest/framework/ops_mit_deploy_risks_deployment_risks.html).
