# AppLink pull request 3 integration onto main

Recorded 8 December 2026, 2:35 AM Asia/Dhaka, after the interrupted GitHub session was resumed from the live repository state. This session merged source only. It did not migrate Neon, deploy or recreate AWS containers, change production environment variables, send SMS or OTP, start a subscription or charge, call live AppLink, or change callback allow-listing or billing configuration.

## 1. Recovered state from the interrupted session

Local checkout at resume:

- Branch `main`, tracking `origin/main`.
- Clean worktree. No stash. No unpushed local commits.
- `HEAD` and `origin/main` were `f6095a0673dc8328c48753d5408bd0a25f49c564` (`Document mobile prototype integration contracts and blockers`).

Remote tips:

| Ref | Tip | Subject |
|---|---|---|
| `origin/main` | `f6095a0673dc8328c48753d5408bd0a25f49c564` | Document mobile prototype integration contracts and blockers |
| `origin/cursor/applink-sms-stage2-31bf` | `2df83e892bc03e88807d0c2b47d5838765675cdb` | Prepare direct AppLink SMS with explicit command outcomes. |
| `origin/cursor/applink-subscription-verify-31bf` | `c953b0da9fbf3ea8e3586db51d88f889534ac4c7` | Merge main into subscription verification before retargeting the pull request. |
| `origin/cursor/vercel-web-31bf` | `8f947b3386e1f8db09e1448cfde9ba504289eb6c` | Merge pull request #2 from md-sazid9089/cursor/applink-sms-stage2-31bf |

GitHub authentication was available for `md-sazid9089`. No token was printed.

[Pull request #2](https://github.com/md-sazid9089/orderfit_appquest2/pull/2) was already merged. Head `cursor/applink-sms-stage2-31bf` at `2df83e892bc03e88807d0c2b47d5838765675cdb`. Its base at merge time was `cursor/vercel-web-31bf`, not `main`. Merge commit `8f947b3386e1f8db09e1448cfde9ba504289eb6c` at 6 December 2026, 3:33 PM Asia/Dhaka.

[Pull request #3](https://github.com/md-sazid9089/orderfit_appquest2/pull/3) was open, not draft, and already based on `main` at `f6095a0673dc8328c48753d5408bd0a25f49c564`. Head `cursor/applink-subscription-verify-31bf` at `c953b0da9fbf3ea8e3586db51d88f889534ac4c7`. GitHub reported `mergeable: true`, `mergeable_state: clean`, `rebaseable: true`, 2 commits, 12 files, +1142 / −3. The feature commit `0b589f5ef216a40eb51c512ceb5d0069e727e505` was already an ancestor of that head.

Repository rulesets came back empty. The branch-protection read returned HTTP 403, so required-check settings could not be listed. GitHub Actions has two active workflows (`.github/workflows/ci.yml` and `.github/workflows/team-progress.yml`) and zero recorded runs.

## 2. Operations already completed

These were left as they stood:

- Pull request #2 was already merged. `2df83e892bc03e88807d0c2b47d5838765675cdb` is an ancestor of `main`. The history commit `8820a8bc0197bfe45a13871a4d5fd243477eb53f` (6 December 2026, 3:34 PM Asia/Dhaka) has parents `93b23dbf07cf3506c2aea10f557a86a46f3de2e1` and `8f947b3386e1f8db09e1448cfde9ba504289eb6c`, so the SMS merge is on `main`. This repository's pull-request API returns 404 for number 13, which is the number named in that commit subject. The commit itself is on `main`.
- Pull request #3 had already been retargeted to `main`. The issue event `base_ref_changed` is 8 December 2026, 1:58 AM Asia/Dhaka, actor `cursor[bot]`.
- `main` had already been merged into the subscription branch as `c953b0da9fbf3ea8e3586db51d88f889534ac4c7` (8 December 2026, 1:57 AM Asia/Dhaka). The merge-base with `main` was `f6095a0673dc8328c48753d5408bd0a25f49c564`. No conflicts remained.
- Checks already posted on `c953b0da9fbf3ea8e3586db51d88f889534ac4c7`: Devin Review success, with the description that the full review was skipped because the trial expired and no credits remained; Vercel success ("Deployment has completed"); Vercel Preview Comments success. Those were preview/status results for the pull-request head, not a production migration.

No rebase, force-push, or second retarget was done.

## 3. Additional operations performed

- Confirmed pull request #3 still contains the full subscription-verification change: migration `0037_mobile_subscription_check`, `pro_verification.py`, the owner route, client and contract types, OpenAPI and Applink tests, `test_subscription_verification.py`, the integration note, and `verifyExistingSubscription` in `mobile/src/lib/api/applink.ts`. The mobile helper posts to OrderFit's own API. It does not call AppLink from the app.
- Inspected the Alembic graph on the combined tree (section 8). `0037` does not depend on `0036`, so integration continued.
- Ran the non-Docker backend suite on the pull-request tree before merging (section 7). Docker was not available, so the disposable PostgreSQL modules were not executed.
- Merged pull request #3 into `main` with a merge commit. No `--admin`, no force-push, and no `--no-verify`.
- Waited until the Vercel status on the merge commit completed (section 9).
- Added this report.

## 4. Pull request #2 final status

[https://github.com/md-sazid9089/orderfit_appquest2/pull/2](https://github.com/md-sazid9089/orderfit_appquest2/pull/2)

- State: merged.
- Merged at 6 December 2026, 3:33 PM Asia/Dhaka.
- Feature commit `2df83e892bc03e88807d0c2b47d5838765675cdb` is on `main`.
- Merge commit into `cursor/vercel-web-31bf`: `8f947b3386e1f8db09e1448cfde9ba504289eb6c`.
- That merge is reachable from `main` through `8820a8bc0197bfe45a13871a4d5fd243477eb53f`.
- This session did not merge it again.

`0036_mobile_sms_command` is the migration that came with that work. It is present on `main` and was not rewritten.

## 5. Pull request #3 final status

[https://github.com/md-sazid9089/orderfit_appquest2/pull/3](https://github.com/md-sazid9089/orderfit_appquest2/pull/3)

- State: merged.
- Base: `main`. Head: `cursor/applink-subscription-verify-31bf`.
- Merged at 8 December 2026, 2:30 AM Asia/Dhaka.
- Merge commit: `25579681913cff87c94afdba1d31fd30f83c9c61`.
- Parents: `f6095a0673dc8328c48753d5408bd0a25f49c564` and `c953b0da9fbf3ea8e3586db51d88f889534ac4c7`.
- Feature commit on `main`: `0b589f5ef216a40eb51c512ceb5d0069e727e505`.
- Diff that landed: the 12 files listed in section 3. No conflict resolution was required in this session.

## 6. Final main commit hash

Integration merge on `main`:

`25579681913cff87c94afdba1d31fd30f83c9c61`

This document is committed after that merge. The tip of `main` after this file is pushed is the commit that adds this report. The subscription-verification tree is the parent above.

## 7. CI results

Before the merge, on `c953b0da9fbf3ea8e3586db51d88f889534ac4c7`:

| Check | Result | When (Asia/Dhaka) |
|---|---|---|
| Devin Review | success; full review skipped, trial expired, no credits | 8 December 2026, 1:59 AM |
| Vercel | success, deployment completed (pull-request preview) | 8 December 2026, 1:59 AM |
| Vercel Preview Comments | success, no unresolved feedback | 8 December 2026, 1:59 AM |

GitHub Actions did not start for that commit or for `main`. The Actions API `total_count` for workflow runs is 0, including after the merge. CI and Team progress are active files and have never produced a run in this repository, so there was no pending Actions check to wait for. Rulesets are empty. Branch protection could not be read (HTTP 403). The merge request did not use an admin bypass, and GitHub accepted it.

After the merge, on `25579681913cff87c94afdba1d31fd30f83c9c61`:

| Check | Result | When (Asia/Dhaka) |
|---|---|---|
| Vercel | pending, "Vercel is deploying your app", then success, "Deployment has completed" | pending 2:30 AM, success 2:31 AM |

Local backend checks on commit `c953b0da9fbf3ea8e3586db51d88f889534ac4c7`, before the merge, from `backend/` with `uv run --locked`:

- Ruff on the pull-request Python files (`0037_mobile_subscription_check.py`, Applink route/client/models/contracts, `pro_verification.py`, and the four touched tests): passed.
- `pytest -q --ignore=tests/test_mobile_postgres.py`: 804 passed, 39 skipped, 1 Starlette deprecation warning, 164 seconds. The new non-Docker cases in `tests/test_applink.py` are in that pass, including the charging-info parser, the redirect refusal, and `test_subscription_check_migration_branches_before_sms_command`.
- `tests/test_subscription_verification.py` is skipped unless `ORDERFIT_MOBILE_TEST_DOCKER=1`. Docker was not available on this machine, so that module and `tests/test_mobile_postgres.py` were not executed. Those are the disposable PostgreSQL checks. They were not pointed at Neon or any shared database.

Ruff on the wider CI file list still reports four findings that are already on `main` and are byte-for-byte unchanged by pull request #3: import order in `backend/orderfit_mobile/applink/config.py`, and three lines over 100 characters in `backend/orderfit_mobile/services/applink_service.py` (lines 114, 170, and 211). They come from the SMS work already on `main`. This session did not edit them.

## 8. Migration dependency analysis

The script directory on the merged tree has 38 revisions and no missing parents. No revision sets `depends_on`.

Shape:

- `0001_mobile_schema` through `0030_mobile_decision_reports` is a single chain.
- `0030_mobile_decision_reports` splits into `0031_apparel` and `0031_mobile_records_coverage`.
- `0031_mobile_records_coverage` continues through `0032_mobile_explicit_terms`, `0033_mobile_business_policy`, and `0034_mobile_accepted_schedule`.
- `0035_merge_apparel` joins `0031_apparel` and `0034_mobile_accepted_schedule`.
- `0036_mobile_sms_command` and `0037_mobile_subscription_check` both have `down_revision = "0035_merge_apparel"`.

Heads after this merge:

- `0036_mobile_sms_command`
- `0037_mobile_subscription_check`

`0037` can be applied independently of `0036`. Its upgrade creates `mobile.applink_subscription_check`, `mobile.applink_check_window`, and `mobile.applink_link_verified_subscription`. Those statements reference `mobile.business`, `mobile.app_user`, and `mobile.membership` from `0002_mobile_identity_orders`, and `mobile.applink_otp_attempt` and `mobile.applink_subscription` from `0021_mobile_applink`. They do not reference the SMS command tables or functions created in `0036`.

From a database at `0035_merge_apparel`, `alembic upgrade 0037_mobile_subscription_check` does not run `0036`. The reverse is also true. `alembic upgrade head` is ambiguous while both heads exist and must not be used. This session did not rewrite migration history and did not apply either revision to any database.

Pull request #2's description said production Alembic was still `0035_merge_apparel`. This session did not connect to Neon, so that production revision was not rechecked.

## 9. Vercel deployment status

Merging to `main` triggered the existing Vercel Git integration. No Vercel setting was changed and no deploy was started by hand.

Evidence: the Vercel GitHub app posted commit status on `25579681913cff87c94afdba1d31fd30f83c9c61`. It was pending at 8 December 2026, 2:30 AM Asia/Dhaka ("Vercel is deploying your app") and success at 2:31 AM ("Deployment has completed"). Deployment page: https://vercel.com/md-sazid9089s-projects/orderfit-appquest2/CE7DzKGwwfigFfEKhNWXNgNQc1RC

The same app had already posted a successful status on the previous `main` tip and a successful preview status on the pull-request head. `mobile/vercel.json` only rewrites paths to `/index.html`. Nothing in that file, the GitHub workflows, or `render.yaml` runs Alembic, writes Neon, or recreates AWS as part of the Vercel build. The web diff in this merge is the `verifyExistingSubscription` client method, which calls the OrderFit API and does not call AppLink by being deployed.

`render.yaml` names a different Git repository, `https://github.com/md-sazid9089/orderfit_appquest`, and says the Render service has no pre-deploy migration and must not carry `ORDERFIT_MOBILE_MIGRATION_URL`. This merge did not push that repository.

Pushing this report can start the same existing Vercel hook again, because the hook follows `main`. The report does not change the API process, the database, or Vercel project settings.

## 10. Confirmation AWS and Neon production remain untouched

This session did not:

- apply a migration to Neon or to any other database
- run `alembic upgrade`
- deploy, recreate, or restart an AWS or Render container
- change production environment variables, callback allow-lists, price, or frequency
- send SMS or OTP, start a subscription, or create a charge
- call a live AppLink endpoint

The only GitHub write was the merge of pull request #3 and the commit that adds this report. The only deployment that followed the merge is the existing Vercel hook described in section 9.

## 11. Remaining steps for production deployment

Human approval is still required. Source on `main` is not a production release.

1. Do not run `alembic upgrade head` while `0036_mobile_sms_command` and `0037_mobile_subscription_check` are both heads. Name the revision.
2. `0037` and `0036` are separate approvals. Applying one does not apply the other. The SMS route still needs `0036` before it can store commands. The new verify route needs `0037` before it can store checks. Shipping the code without the matching revision will fail at the missing table.
3. Run `tests/test_subscription_verification.py` and `tests/test_mobile_postgres.py` with `ORDERFIT_MOBILE_TEST_DOCKER=1` against a disposable PostgreSQL container. This session could not run them. Then apply `0037_mobile_subscription_check` on a disposable copy of production before any Neon write. Use the migration-owner URL from an operator shell. Do not put that URL on the runtime service.
4. Deploy or restart the API container only under a separate approval, after the chosen revision is on the database the container uses. This merge did not do that.
5. Leave live AppLink URLs, callback allow-lists, price, and frequency unchanged until that approval exists. A charging-info result still does not grant a subscription unless this owner already has a handset-PIN record for the same billing address.
