\getenv migrator_password ORDERFIT_MOBILE_MIGRATOR_PASSWORD
\getenv runtime_password ORDERFIT_MOBILE_RUNTIME_PASSWORD

BEGIN;
CREATE ROLE mobile_migrator LOGIN PASSWORD :'migrator_password';
CREATE ROLE mobile_runtime LOGIN PASSWORD :'runtime_password';
ALTER DATABASE orderfit_mobile OWNER TO mobile_migrator;
REVOKE ALL ON DATABASE orderfit_mobile FROM PUBLIC;
GRANT CONNECT ON DATABASE orderfit_mobile TO mobile_runtime;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
COMMIT;
