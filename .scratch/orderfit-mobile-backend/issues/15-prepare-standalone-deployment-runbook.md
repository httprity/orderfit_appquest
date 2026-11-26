# 15: Prepare the standalone deployment runbook

**What to build:** Give the deployment owner a usable runbook for preparing and later operating the standalone mobile API and PostgreSQL.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Document configuration names, migration and restricted runtime roles, secret handling, readiness, mobile API targeting, and startup and recovery procedures. Describe the current request-driven evaluation model and the conditions for adding a worker.
- [ ] Validate applicable commands against a disposable local environment. Include how to check the migration head, readiness and a persisted Order workflow, and how to respond to a failed release.
- [ ] List the hosted checks that remain for the deployment phase. This ticket records local evidence and does not deploy.
