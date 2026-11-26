"""Add Applink subscriptions, OTP attempts, CaaS ledger, webhooks, USSD sessions, and SMS logs."""

from alembic import op

revision = "0021_mobile_applink"
down_revision = "0020_mobile_obligation_dates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.applink_subscription (
            business_id uuid PRIMARY KEY REFERENCES mobile.business ON DELETE CASCADE,
            state text NOT NULL CHECK (
                state IN (
                    'NOT_LINKED',
                    'INITIAL',
                    'REG_PENDING',
                    'REGISTERED',
                    'TRIAL',
                    'TEMPORARY_BLOCKED',
                    'UNREGISTERED'
                )
            ),
            subscriber_id text,
            msisdn_display text,
            plan_name text NOT NULL DEFAULT 'OrderFit Pro',
            amount_bdt text NOT NULL DEFAULT 'TBD',
            frequency text NOT NULL DEFAULT 'monthly',
            consent_text text,
            consented_by uuid REFERENCES mobile.app_user,
            consented_at timestamptz,
            confirmed_at timestamptz,
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX applink_sub_subscriber_idx
            ON mobile.applink_subscription (subscriber_id)
            WHERE subscriber_id IS NOT NULL;

        CREATE TABLE mobile.applink_otp_window (
            scope bytea NOT NULL,
            starts_at timestamptz NOT NULL,
            attempts integer NOT NULL,
            PRIMARY KEY (scope, starts_at)
        );
        CREATE INDEX ON mobile.applink_otp_window (starts_at);

        CREATE TABLE mobile.applink_otp_attempt (
            attempt_id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES mobile.app_user ON DELETE CASCADE,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            subscriber_id text NOT NULL,
            msisdn_display text NOT NULL,
            reference_no text NOT NULL,
            consent_text text NOT NULL,
            expires_at timestamptz NOT NULL,
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            max_attempts integer NOT NULL DEFAULT 5 CHECK (max_attempts > 0),
            verified_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (business_id, user_id, command_key)
        );

        CREATE TABLE mobile.applink_charge (
            charge_id text PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            external_trx_id text UNIQUE NOT NULL,
            request_correlator text,
            internal_trx_id text,
            subscriber_id text NOT NULL,
            purpose text NOT NULL,
            amount_bdt text NOT NULL,
            paid_amount_bdt text,
            balance_due_bdt text,
            state text NOT NULL CHECK (
                state IN ('PENDING_OTP', 'SUBMITTED', 'PAID', 'FAILED', 'UNKNOWN')
            ),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            settled_at timestamptz,
            UNIQUE (business_id, created_by, command_key)
        );

        CREATE TABLE mobile.applink_webhook_event (
            id uuid PRIMARY KEY,
            kind text NOT NULL,
            idempotency_key text NOT NULL,
            payload jsonb NOT NULL,
            status text NOT NULL DEFAULT 'PENDING' CHECK (
                status IN ('PENDING', 'PROCESSED', 'FAILED')
            ),
            error text,
            received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            processed_at timestamptz,
            UNIQUE (kind, idempotency_key)
        );

        CREATE TABLE mobile.applink_ussd_session (
            session_id text PRIMARY KEY,
            source_address text NOT NULL,
            node text NOT NULL,
            expires_at timestamptz NOT NULL,
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );

        CREATE TABLE mobile.applink_sms_log (
            id uuid PRIMARY KEY,
            business_id uuid REFERENCES mobile.business ON DELETE SET NULL,
            direction text NOT NULL CHECK (direction IN ('MO', 'MT')),
            request_id text,
            masked_address text NOT NULL,
            delivery_status text,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );

        -- Row-level security for tenant-owned tables
        ALTER TABLE mobile.applink_subscription ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.applink_otp_attempt ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.applink_charge ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.applink_sms_log ENABLE ROW LEVEL SECURITY;

        CREATE POLICY sub_member_read ON mobile.applink_subscription
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_subscription.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                )
            );
        CREATE POLICY sub_manager_write ON mobile.applink_subscription
            FOR ALL TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_subscription.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role IN ('owner', 'risk_officer')
                )
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_subscription.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        CREATE POLICY otp_manager_all ON mobile.applink_otp_attempt
            FOR ALL TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_otp_attempt.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        CREATE POLICY charge_member_read ON mobile.applink_charge
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_charge.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                )
            );
        CREATE POLICY charge_manager_write ON mobile.applink_charge
            FOR ALL TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_charge.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role IN ('owner', 'risk_officer')
                )
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_charge.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        CREATE POLICY sms_log_member_read ON mobile.applink_sms_log
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_sms_log.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                )
            );
        CREATE POLICY sms_log_manager_insert ON mobile.applink_sms_log
            FOR INSERT TO mobile_runtime WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_sms_log.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        GRANT SELECT, INSERT, UPDATE ON mobile.applink_subscription TO mobile_runtime;
        GRANT SELECT, INSERT, UPDATE, DELETE ON mobile.applink_otp_window TO mobile_runtime;
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_otp_attempt TO mobile_runtime;
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_charge TO mobile_runtime;
        GRANT SELECT, INSERT ON mobile.applink_sms_log TO mobile_runtime;

        -- SECURITY DEFINER helpers for IP-filtered inbound Applink webhooks (no user session scope)
        CREATE FUNCTION mobile.record_applink_webhook(
            p_id uuid, p_kind text, p_key text, p_payload jsonb
        ) RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
        DECLARE
            inserted_id uuid;
        BEGIN
            INSERT INTO mobile.applink_webhook_event (id, kind, idempotency_key, payload)
            VALUES (p_id, p_kind, p_key, p_payload)
            ON CONFLICT (kind, idempotency_key) DO NOTHING
            RETURNING id INTO inserted_id;
            RETURN inserted_id IS NOT NULL;
        END;
        $$;

        CREATE FUNCTION mobile.mark_applink_webhook(
            p_kind text, p_key text, p_status text, p_error text DEFAULT NULL
        ) RETURNS void
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
            UPDATE mobile.applink_webhook_event
               SET status = p_status,
                   error = p_error,
                   processed_at = clock_timestamp()
             WHERE kind = p_kind AND idempotency_key = p_key;
        $$;

        CREATE FUNCTION mobile.reconcile_applink_subscription(
            p_subscriber_id text, p_state text, p_confirmed_at timestamptz DEFAULT NULL
        ) RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
        DECLARE
            updated_count integer;
        BEGIN
            UPDATE mobile.applink_subscription
               SET state = p_state,
                   confirmed_at = COALESCE(p_confirmed_at, confirmed_at),
                   updated_at = clock_timestamp()
             WHERE subscriber_id = p_subscriber_id;
            GET DIAGNOSTICS updated_count = ROW_COUNT;
            RETURN updated_count;
        END;
        $$;

        CREATE FUNCTION mobile.reconcile_applink_charge(
            p_external_trx_id text,
            p_internal_trx_id text,
            p_state text,
            p_paid_amount text,
            p_balance_due text
        ) RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
        DECLARE
            updated_count integer;
        BEGIN
            UPDATE mobile.applink_charge
               SET state = p_state,
                   internal_trx_id = COALESCE(p_internal_trx_id, internal_trx_id),
                   paid_amount_bdt = COALESCE(p_paid_amount, paid_amount_bdt),
                   balance_due_bdt = COALESCE(p_balance_due, balance_due_bdt),
                   settled_at = CASE
                       WHEN p_state = 'PAID' THEN clock_timestamp()
                       ELSE settled_at
                   END,
                   updated_at = clock_timestamp()
             WHERE external_trx_id = p_external_trx_id
               AND state <> 'PAID';
            GET DIAGNOSTICS updated_count = ROW_COUNT;
            RETURN updated_count;
        END;
        $$;

        CREATE FUNCTION mobile.upsert_applink_ussd_session(
            p_session_id text, p_source text, p_node text, p_ttl_seconds integer DEFAULT 120
        ) RETURNS void
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
            INSERT INTO mobile.applink_ussd_session (
                session_id, source_address, node, expires_at, updated_at
            )
            VALUES (
                p_session_id,
                p_source,
                p_node,
                clock_timestamp() + make_interval(secs => p_ttl_seconds),
                clock_timestamp()
            )
            ON CONFLICT (session_id) DO UPDATE
               SET node = EXCLUDED.node,
                   source_address = EXCLUDED.source_address,
                   expires_at = EXCLUDED.expires_at,
                   updated_at = clock_timestamp();
        $$;

        CREATE FUNCTION mobile.read_applink_ussd_session(p_session_id text)
        RETURNS text
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
            SELECT node FROM mobile.applink_ussd_session
             WHERE session_id = p_session_id AND expires_at > clock_timestamp();
        $$;

        CREATE FUNCTION mobile.delete_applink_ussd_session(p_session_id text)
        RETURNS void
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
            DELETE FROM mobile.applink_ussd_session WHERE session_id = p_session_id;
        $$;

        CREATE FUNCTION mobile.record_applink_sms_event(
            p_id uuid,
            p_direction text,
            p_request_id text,
            p_masked_address text,
            p_status text DEFAULT NULL
        ) RETURNS void
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = mobile, pg_catalog
        AS $$
            INSERT INTO mobile.applink_sms_log (
                id, business_id, direction, request_id, masked_address, delivery_status
            )
            VALUES (p_id, NULL, p_direction, p_request_id, p_masked_address, p_status);
        $$;

        REVOKE ALL ON FUNCTION mobile.record_applink_webhook(
            uuid, text, text, jsonb
        ) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.mark_applink_webhook(
            text, text, text, text
        ) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.reconcile_applink_subscription(
            text, text, timestamptz
        ) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.reconcile_applink_charge(
            text, text, text, text, text
        ) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.upsert_applink_ussd_session(
            text, text, text, integer
        ) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.read_applink_ussd_session(text) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.delete_applink_ussd_session(text) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.record_applink_sms_event(
            uuid, text, text, text, text
        ) FROM PUBLIC;

        GRANT EXECUTE ON FUNCTION mobile.record_applink_webhook(
            uuid, text, text, jsonb
        ) TO mobile_runtime;
        GRANT EXECUTE ON FUNCTION mobile.mark_applink_webhook(
            text, text, text, text
        ) TO mobile_runtime;
        GRANT EXECUTE ON FUNCTION mobile.reconcile_applink_subscription(
            text, text, timestamptz
        ) TO mobile_runtime;
        GRANT EXECUTE ON FUNCTION mobile.reconcile_applink_charge(
            text, text, text, text, text
        ) TO mobile_runtime;
        GRANT EXECUTE ON FUNCTION mobile.upsert_applink_ussd_session(
            text, text, text, integer
        ) TO mobile_runtime;
        GRANT EXECUTE ON FUNCTION mobile.read_applink_ussd_session(text) TO mobile_runtime;
        GRANT EXECUTE ON FUNCTION mobile.delete_applink_ussd_session(text) TO mobile_runtime;
        GRANT EXECUTE ON FUNCTION mobile.record_applink_sms_event(
            uuid, text, text, text, text
        ) TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION IF EXISTS mobile.record_applink_sms_event(uuid, text, text, text, text);
        DROP FUNCTION IF EXISTS mobile.delete_applink_ussd_session(text);
        DROP FUNCTION IF EXISTS mobile.read_applink_ussd_session(text);
        DROP FUNCTION IF EXISTS mobile.upsert_applink_ussd_session(text, text, text, integer);
        DROP FUNCTION IF EXISTS mobile.reconcile_applink_charge(text, text, text, text, text);
        DROP FUNCTION IF EXISTS mobile.reconcile_applink_subscription(text, text, timestamptz);
        DROP FUNCTION IF EXISTS mobile.mark_applink_webhook(text, text, text, text);
        DROP FUNCTION IF EXISTS mobile.record_applink_webhook(uuid, text, text, jsonb);
        DROP TABLE IF EXISTS mobile.applink_sms_log;
        DROP TABLE IF EXISTS mobile.applink_ussd_session;
        DROP TABLE IF EXISTS mobile.applink_webhook_event;
        DROP TABLE IF EXISTS mobile.applink_charge;
        DROP TABLE IF EXISTS mobile.applink_otp_attempt;
        DROP TABLE IF EXISTS mobile.applink_otp_window;
        DROP TABLE IF EXISTS mobile.applink_subscription;
    """)
