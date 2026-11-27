from alembic import op

revision = "0027_mobile_pro_activation"
down_revision = "0026_mobile_cancel_corrections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.applink_otp_attempt
            ALTER COLUMN reference_no DROP NOT NULL,
            ADD COLUMN terms_version text,
            ADD COLUMN phase text NOT NULL DEFAULT 'CLOSED'
                CHECK (phase IN ('REQUESTING', 'READY', 'VERIFYING', 'SUBMITTED', 'CLOSED')),
            ADD COLUMN send_error text, ADD COLUMN sent boolean NOT NULL DEFAULT false,
            ADD COLUMN consent_plan jsonb,
            ADD COLUMN resolution_evidence jsonb NOT NULL DEFAULT '[]'::jsonb;

        CREATE TABLE mobile.applink_otp_cooldown (
            scope bytea PRIMARY KEY,
            available_after timestamptz NOT NULL
        );
        CREATE INDEX ON mobile.applink_otp_cooldown (available_after);
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_otp_cooldown TO mobile_runtime;

        ALTER TABLE mobile.applink_subscription
            ADD COLUMN billing_address text,
            ADD COLUMN activation_id uuid REFERENCES mobile.applink_otp_attempt,
            ADD COLUMN reconcile_after timestamptz;

        -- Recover the original number wherever the old flow persisted it.
        UPDATE mobile.applink_subscription AS s
           SET billing_address = COALESCE(
               (SELECT a.subscriber_id FROM mobile.applink_otp_attempt AS a
                 WHERE a.business_id = s.business_id AND a.verified_at IS NOT NULL
                 ORDER BY a.verified_at DESC LIMIT 1),
               CASE WHEN s.subscriber_id ~ '^tel:[+]?(8801[0-9]{9})$'
                    THEN replace(s.subscriber_id, '+', '') END
           ),
               reconcile_after = clock_timestamp()
         WHERE s.state IN ('INITIAL', 'REG_PENDING', 'REGISTERED', 'TRIAL', 'TEMPORARY_BLOCKED');

        DO $$
        BEGIN
            IF EXISTS (
                SELECT billing_address FROM mobile.applink_subscription
                 WHERE billing_address IS NOT NULL AND state NOT IN ('NOT_LINKED', 'UNREGISTERED')
                 GROUP BY billing_address HAVING count(*) > 1
                UNION ALL
                SELECT subscriber_id FROM mobile.applink_subscription
                 WHERE subscriber_id IS NOT NULL AND state NOT IN ('NOT_LINKED', 'UNREGISTERED')
                 GROUP BY subscriber_id HAVING count(*) > 1
            ) THEN
                RAISE EXCEPTION USING MESSAGE = 'Conflicting existing Applink reservations',
                    HINT = 'Confirm carrier ownership and resolve duplicate Plan records before '
                           'retrying migration 0027. See APPLINK-INTEGRATION.md.';
            END IF;
        END
        $$;
        CREATE UNIQUE INDEX applink_billing_reservation
            ON mobile.applink_subscription (billing_address)
            WHERE billing_address IS NOT NULL AND state NOT IN ('NOT_LINKED', 'UNREGISTERED');
        CREATE UNIQUE INDEX applink_subscriber_reservation
            ON mobile.applink_subscription (subscriber_id)
            WHERE subscriber_id IS NOT NULL AND state NOT IN ('NOT_LINKED', 'UNREGISTERED');
        CREATE UNIQUE INDEX applink_current_activation
            ON mobile.applink_subscription (activation_id)
            WHERE activation_id IS NOT NULL;
        CREATE INDEX applink_otp_expiry ON mobile.applink_otp_attempt (expires_at)
            WHERE phase IN ('REQUESTING', 'READY');
        CREATE INDEX applink_reconcile_due ON mobile.applink_subscription (reconcile_after)
            WHERE reconcile_after IS NOT NULL;

        CREATE TABLE mobile.applink_verify_command (
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES mobile.app_user ON DELETE CASCADE,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            response jsonb,
            error_code text,
            PRIMARY KEY (business_id, user_id, command_key)
        );
        ALTER TABLE mobile.applink_verify_command ENABLE ROW LEVEL SECURITY;
        CREATE POLICY applink_verify_owner ON mobile.applink_verify_command
            TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_verify_command.business_id
                      AND m.user_id = applink_verify_command.user_id AND m.role = 'owner')
            );
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_verify_command TO mobile_runtime;

        CREATE FUNCTION mobile.applink_expire_signup() RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            DELETE FROM mobile.applink_otp_cooldown WHERE scope IN (
                SELECT scope FROM mobile.applink_otp_cooldown
                WHERE available_after < clock_timestamp() - interval '5 minutes'
                ORDER BY available_after LIMIT 100 FOR UPDATE SKIP LOCKED
            );
            DELETE FROM mobile.applink_otp_window WHERE (scope, starts_at) IN (
                SELECT scope, starts_at FROM mobile.applink_otp_window
                WHERE starts_at < clock_timestamp() - interval '15 minutes'
                ORDER BY starts_at LIMIT 100 FOR UPDATE SKIP LOCKED
            );
            WITH expired AS (
                SELECT a.attempt_id
                FROM mobile.applink_otp_attempt AS a
                JOIN mobile.applink_subscription AS s ON s.activation_id = a.attempt_id
                WHERE s.state = 'INITIAL' AND a.phase IN ('REQUESTING', 'READY')
                  AND a.expires_at <= clock_timestamp()
                ORDER BY a.expires_at LIMIT 100 FOR UPDATE OF s SKIP LOCKED
            ), released AS (
                UPDATE mobile.applink_subscription AS s
                   SET state = 'NOT_LINKED', billing_address = NULL, subscriber_id = NULL,
                       msisdn_display = NULL, reconcile_after = NULL,
                       updated_at = clock_timestamp()
                  FROM expired WHERE s.activation_id = expired.attempt_id
                RETURNING s.activation_id
            )
            UPDATE mobile.applink_otp_attempt AS a
               SET phase = 'CLOSED', reference_no = NULL
              FROM released WHERE a.attempt_id = released.activation_id;
        $$;

        CREATE FUNCTION mobile.applink_claim_reconciliation()
        RETURNS TABLE (business_id uuid, subscriber_id text, lease timestamptz)
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            WITH due AS (
                SELECT s.business_id FROM mobile.applink_subscription AS s
                WHERE s.reconcile_after <= clock_timestamp()
                  AND s.state IN ('INITIAL', 'REG_PENDING', 'REGISTERED', 'TRIAL',
                                  'TEMPORARY_BLOCKED')
                  AND s.subscriber_id IS NOT NULL
                ORDER BY s.reconcile_after LIMIT 10 FOR UPDATE SKIP LOCKED
            )
            UPDATE mobile.applink_subscription AS s
               SET reconcile_after = clock_timestamp() + interval '2 minutes'
              FROM due WHERE s.business_id = due.business_id
            RETURNING s.business_id, s.subscriber_id, s.reconcile_after;
        $$;

        CREATE FUNCTION mobile.applink_apply_reconciliation(
            p_business uuid, p_subscriber text, p_lease timestamptz, p_state text
        ) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            UPDATE mobile.applink_subscription AS s
               SET state = p_state,
                   confirmed_at = CASE WHEN p_state IN ('REGISTERED', 'TRIAL')
                                       THEN clock_timestamp() END,
                   updated_at = clock_timestamp(),
                   reconcile_after = CASE
                       WHEN p_state = 'UNREGISTERED' THEN NULL
                       WHEN p_state = 'REG_PENDING' THEN clock_timestamp() + interval '30 seconds'
                       ELSE clock_timestamp() + interval '15 minutes' END
             WHERE s.business_id = p_business AND s.subscriber_id = p_subscriber
               AND s.reconcile_after = p_lease
               AND s.state IN ('INITIAL', 'REG_PENDING', 'REGISTERED', 'TRIAL', 'TEMPORARY_BLOCKED')
               AND p_state IN ('REG_PENDING', 'REGISTERED', 'TRIAL', 'TEMPORARY_BLOCKED',
                               'UNREGISTERED')
               -- Inactive observations during activation can precede delayed settlement.
               AND (s.state <> 'REG_PENDING' OR p_state <> 'UNREGISTERED'
                    OR (s.activation_id IS NULL
                        AND s.updated_at <= clock_timestamp() - interval '15 minutes'));
        $$;

        CREATE FUNCTION mobile.applink_schedule_reconciliation(p_subscriber text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            UPDATE mobile.applink_subscription AS s SET reconcile_after = clock_timestamp()
             WHERE s.subscriber_id = p_subscriber
               AND s.state IN ('INITIAL', 'REG_PENDING', 'REGISTERED', 'TRIAL', 'TEMPORARY_BLOCKED')
               AND NOT EXISTS (SELECT FROM mobile.applink_otp_attempt AS a
                   WHERE a.attempt_id = s.activation_id AND a.phase = 'VERIFYING');
        $$;

        CREATE FUNCTION mobile.applink_confirm_opt_out(p_subscriber text) RETURNS void
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            UPDATE mobile.applink_subscription AS s
               SET state = 'UNREGISTERED', confirmed_at = NULL,
                   reconcile_after = NULL, updated_at = clock_timestamp()
             WHERE s.subscriber_id = p_subscriber
               AND s.state IN ('INITIAL', 'REG_PENDING', 'REGISTERED', 'TRIAL',
                               'TEMPORARY_BLOCKED');
        $$;

        CREATE FUNCTION mobile.resolve_applink_activation(
            p_attempt uuid, p_carrier_case text, p_match text, p_verified_subscriber text
        ) RETURNS boolean
        LANGUAGE plpgsql SET search_path = pg_catalog, mobile AS $$
        DECLARE
            pending record;
        BEGIN
            IF p_carrier_case IS NULL OR p_carrier_case !~ '^[a-zA-Z0-9._-]{1,128}$'
                OR (p_verified_subscriber IS NOT NULL
                    AND p_verified_subscriber !~ '^tel:[^[:space:]]{1,200}$')
            THEN
                RETURN false;
            END IF;
            SELECT s.business_id, s.subscriber_id, a.phase, a.reference_no
              INTO pending
              FROM mobile.applink_subscription AS s
              JOIN mobile.applink_otp_attempt AS a ON a.attempt_id = s.activation_id
             WHERE s.activation_id = p_attempt AND s.state = 'REG_PENDING'
             FOR UPDATE OF s, a;
            IF NOT FOUND OR p_match IS NULL OR NOT COALESCE(
                (pending.phase = 'VERIFYING' AND pending.reference_no = p_match)
                OR (pending.phase = 'SUBMITTED' AND pending.subscriber_id = p_match
                    AND p_verified_subscriber IS NULL), false
            ) THEN
                RETURN false;
            END IF;
            UPDATE mobile.applink_subscription
               SET state = CASE WHEN p_verified_subscriber IS NULL THEN 'NOT_LINKED'
                                ELSE 'REG_PENDING' END,
                   billing_address = CASE WHEN p_verified_subscriber IS NOT NULL
                                          THEN billing_address END,
                   msisdn_display = CASE WHEN p_verified_subscriber IS NOT NULL
                                         THEN msisdn_display END,
                   subscriber_id = p_verified_subscriber,
                   confirmed_at = NULL,
                   reconcile_after = CASE WHEN p_verified_subscriber IS NOT NULL
                                           THEN clock_timestamp() END,
                   updated_at = clock_timestamp()
             WHERE business_id = pending.business_id;
            UPDATE mobile.applink_otp_attempt
               SET phase = CASE WHEN p_verified_subscriber IS NULL THEN 'CLOSED'
                                ELSE 'SUBMITTED' END,
                   reference_no = NULL,
                   resolution_evidence = resolution_evidence || jsonb_build_array(
                       jsonb_build_object('case_id', p_carrier_case,
                           'recorded_at', clock_timestamp(),
                           'outcome', CASE WHEN p_verified_subscriber IS NULL THEN 'CLOSED'
                                           ELSE 'VERIFIED' END)
                   )
             WHERE attempt_id = p_attempt;
            RETURN true;
        END
        $$;

        REVOKE EXECUTE ON FUNCTION mobile.reconcile_applink_subscription(text, text, timestamptz)
            FROM mobile_runtime;
        REVOKE ALL ON FUNCTION mobile.applink_expire_signup(),
            mobile.applink_claim_reconciliation(),
            mobile.applink_apply_reconciliation(uuid, text, timestamptz, text),
            mobile.applink_schedule_reconciliation(text),
            mobile.applink_confirm_opt_out(text),
            mobile.resolve_applink_activation(uuid, text, text, text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.applink_expire_signup(),
            mobile.applink_claim_reconciliation(),
            mobile.applink_apply_reconciliation(uuid, text, timestamptz, text),
            mobile.applink_schedule_reconciliation(text),
            mobile.applink_confirm_opt_out(text) TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.applink_otp_attempt WHERE terms_version IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot downgrade after a versioned Pro signup has been recorded';
            END IF;
        END
        $$;
        DROP FUNCTION mobile.resolve_applink_activation(uuid, text, text, text);
        DROP FUNCTION mobile.applink_confirm_opt_out(text);
        DROP FUNCTION mobile.applink_schedule_reconciliation(text);
        DROP FUNCTION mobile.applink_apply_reconciliation(uuid, text, timestamptz, text);
        DROP FUNCTION mobile.applink_claim_reconciliation();
        DROP FUNCTION mobile.applink_expire_signup();
        GRANT EXECUTE ON FUNCTION mobile.reconcile_applink_subscription(text, text, timestamptz)
            TO mobile_runtime;
        DROP TABLE mobile.applink_verify_command, mobile.applink_otp_cooldown;
        DROP INDEX mobile.applink_reconcile_due, mobile.applink_subscriber_reservation,
            mobile.applink_billing_reservation, mobile.applink_current_activation,
            mobile.applink_otp_expiry;
        ALTER TABLE mobile.applink_subscription DROP COLUMN reconcile_after,
            DROP COLUMN activation_id, DROP COLUMN billing_address;
        UPDATE mobile.applink_otp_attempt SET reference_no = '' WHERE reference_no IS NULL;
        ALTER TABLE mobile.applink_otp_attempt DROP COLUMN send_error, DROP COLUMN sent,
            DROP COLUMN phase, DROP COLUMN terms_version, DROP COLUMN consent_plan,
            DROP COLUMN resolution_evidence,
            ALTER COLUMN reference_no SET NOT NULL;
    """)
