# 15: Prepare the standalone deployment runbook

**What to build:** Give the deployment owner a usable runbook for preparing and later operating the standalone mobile API and PostgreSQL.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] Document configuration names, migration and restricted runtime roles, secret handling, readiness, mobile API targeting, and startup and recovery procedures. Describe the current request-driven evaluation model and the conditions for adding a worker.
- [x] Validate applicable commands against a disposable local environment. Include how to check the migration head, readiness and a persisted Order workflow, and how to respond to a failed release.
- [x] List the hosted checks that remain for the deployment phase. This ticket records local evidence and does not deploy.

## Answer

Merged `ticket/15-prepare-standalone-deployment-runbook` (including `0dafa13` and the standalone runbook commit) into `backend/integration-mobile`.

- **Deliverables:** Added `docs/appquest/DEPLOYMENT-RUNBOOK.md` and linked it from `docs/appquest/README.md` and `backend/README.md`.
- **Coverage:** Documents configuration names (`ORDERFIT_MOBILE_*`, `EXPO_PUBLIC_*`), least-privilege PostgreSQL roles (`mobile_bootstrap`, `mobile_migrator`, `mobile_runtime`), secret handling, `/health` and `/ready` probes, mobile API targeting, the current request-driven evaluation model and worker criteria, disposable local startup/validation/rollback procedures, and remaining hosted deployment checks (`OPS-01`, `OPS-02`, `SD-04`, `QA-04`, `FE-12`).
- **Validation:**
  - Verified on `backend/integration-mobile`: `cd backend; uv run --locked ruff check .` (`All checks passed!`) and verified all referenced file paths in `docs/appquest/DEPLOYMENT-RUNBOOK.md` exist (`MISSING: []`).
  - Ticket branch local validation recorded in `docs/appquest/DEPLOYMENT-RUNBOOK.md`: `alembic heads` (`0014_mobile_order_acceptance`), `pytest -q` (`168 passed, 17 skipped`), `ORDERFIT_MOBILE_TEST_DOCKER=1 pytest -q tests/test_mobile_postgres.py` (`17 passed`), and disposable `backend/compose.yaml` `api` startup with `/health` and `/ready` returning `200`.
