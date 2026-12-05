# Mobile PostgreSQL on Neon

Use a dedicated `orderfit_mobile` database. Configure the API with a restricted
pooled `ORDERFIT_MOBILE_DATABASE_URL`. Configure the operator shell with a
separate direct `ORDERFIT_MOBILE_MIGRATION_URL`. Both URLs require verified TLS.
The [mobile deployment runbook](../appquest/DEPLOYMENT-RUNBOOK.md) covers
provisioning, migrations, readiness, and recovery.

The [original web database runbook](https://github.com/httprity/orderfit_appquest/blob/ad3ab4634fd9d395dded84f931440855d8a17c09/docs/deployment/neon.md)
records pre-mobile architecture and operational evidence.
