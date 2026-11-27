"""Persist Pro cancellation before carrier contact and retain the number until confirmed."""

from alembic import op

revision = "0028_mobile_pro_cancellation"
down_revision = "0027_mobile_pro_activation"
branch_labels = None
depends_on = None

_STATES = """'NOT_LINKED', 'INITIAL', 'REG_PENDING', 'REGISTERED', 'TRIAL',
             'TEMPORARY_BLOCKED', 'UNREGISTERED'"""


def _subscription_constraint(states: str) -> None:
    op.execute(f"""
        ALTER TABLE mobile.applink_subscription DROP CONSTRAINT applink_subscription_state_check,
            ADD CONSTRAINT applink_subscription_state_check CHECK (state IN ({states}));
    """)


def _schedule_reconciliation(cancellation: str, unclaimed: str = "") -> None:
    op.execute(f"""
        CREATE OR REPLACE FUNCTION mobile.applink_schedule_reconciliation(p_subscriber text)
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            UPDATE mobile.applink_subscription AS s SET reconcile_after = clock_timestamp()
             WHERE s.subscriber_id = p_subscriber
               AND s.state IN ('INITIAL', 'REG_PENDING', 'REGISTERED', 'TRIAL',
                               'TEMPORARY_BLOCKED'{cancellation}) {unclaimed}
               AND NOT EXISTS (SELECT FROM mobile.applink_otp_attempt AS a
                   WHERE a.attempt_id = s.activation_id AND a.phase = 'VERIFYING');
        $$;
    """)


def upgrade() -> None:
    _subscription_constraint(_STATES + ", 'CANCEL_PENDING'")
    op.execute("""
        ALTER TABLE mobile.applink_subscription
            ADD COLUMN cancel_attempted boolean NOT NULL DEFAULT false,
            ADD COLUMN cancel_claim uuid,
            ADD COLUMN cancel_sms_address text;

        CREATE TABLE mobile.applink_cancel_command (
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES mobile.app_user ON DELETE CASCADE,
            command_key uuid NOT NULL,
            response jsonb,
            PRIMARY KEY (business_id, user_id, command_key)
        );
        ALTER TABLE mobile.applink_cancel_command ENABLE ROW LEVEL SECURITY;
        CREATE POLICY applink_cancel_owner ON mobile.applink_cancel_command TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_cancel_command.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role = 'owner')
            );
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_cancel_command TO mobile_runtime;

        CREATE FUNCTION mobile.applink_request_opt_out(p_source text)
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            WITH candidates AS (
                SELECT s.business_id, s.activation_id
                  FROM mobile.applink_subscription AS s
                 WHERE s.state IN ('REG_PENDING', 'REGISTERED', 'TRIAL',
                                   'TEMPORARY_BLOCKED', 'CANCEL_PENDING')
                   AND s.subscriber_id IS NOT NULL
                   AND (s.subscriber_id = p_source OR s.billing_address = CASE
                       WHEN p_source ~ '^tel:[+]?(8801[0-9]{9})$' THEN replace(p_source, '+', '')
                   END)
                 LIMIT 2
            )
            UPDATE mobile.applink_subscription AS s
               SET state = 'CANCEL_PENDING',
                   cancel_sms_address = coalesce(s.cancel_sms_address, p_source),
                   reconcile_after = CASE WHEN s.state = 'CANCEL_PENDING' THEN s.reconcile_after
                                          ELSE clock_timestamp() END,
                   updated_at = clock_timestamp(), confirmed_at = NULL
              FROM candidates AS c
             WHERE (SELECT count(*) FROM candidates) = 1
               AND s.business_id = c.business_id
               AND s.activation_id IS NOT DISTINCT FROM c.activation_id
               AND (s.state <> 'CANCEL_PENDING' OR s.cancel_sms_address IS NULL)
               AND s.state IN ('REG_PENDING', 'REGISTERED', 'TRIAL',
                               'TEMPORARY_BLOCKED', 'CANCEL_PENDING');
        $$;

        CREATE FUNCTION mobile.applink_claim_cancellation(
            p_send boolean, p_lookup boolean, p_claim uuid
        )
        RETURNS TABLE (business_id uuid, subscriber_id text, cancel_attempted boolean)
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            WITH due AS (
                SELECT s.business_id, s.cancel_attempted
                  FROM mobile.applink_subscription AS s
                 WHERE s.state = 'CANCEL_PENDING' AND s.reconcile_after <= clock_timestamp()
                   AND CASE WHEN s.cancel_attempted THEN p_lookup ELSE p_send END
                 ORDER BY s.reconcile_after, s.business_id
                 LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            UPDATE mobile.applink_subscription AS s
               SET cancel_claim = p_claim, cancel_attempted = true,
                   reconcile_after = clock_timestamp() + interval '2 minutes'
              FROM due WHERE s.business_id = due.business_id
            RETURNING s.business_id, s.subscriber_id, due.cancel_attempted;
        $$;

        CREATE FUNCTION mobile.applink_lock_cancellation(
            p_business uuid, p_subscriber text, p_claim uuid
        ) RETURNS TABLE (cancel_sms_address text)
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            SELECT s.cancel_sms_address FROM mobile.applink_subscription AS s
             WHERE s.business_id = p_business AND s.subscriber_id = p_subscriber
               AND s.cancel_claim = p_claim AND s.state = 'CANCEL_PENDING'
             FOR UPDATE;
        $$;

        CREATE FUNCTION mobile.applink_record_cancellation(
            p_business uuid, p_subscriber text, p_claim uuid, p_confirmed boolean, p_retry boolean
        ) RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            UPDATE mobile.applink_subscription AS s
               SET state = CASE WHEN p_confirmed THEN 'UNREGISTERED' ELSE s.state END,
                   cancel_attempted = NOT (p_confirmed OR p_retry), cancel_claim = NULL,
                   cancel_sms_address = CASE WHEN p_confirmed THEN NULL
                                             ELSE s.cancel_sms_address END,
                   reconcile_after = CASE WHEN p_confirmed THEN NULL
                                          ELSE clock_timestamp() + interval '2 minutes' END,
                   updated_at = clock_timestamp()
             WHERE s.business_id = p_business AND s.subscriber_id = p_subscriber
               AND s.cancel_claim = p_claim AND s.state = 'CANCEL_PENDING';
        $$;

        REVOKE EXECUTE ON FUNCTION mobile.applink_confirm_opt_out(text) FROM mobile_runtime;
        REVOKE ALL ON FUNCTION mobile.applink_request_opt_out(text),
            mobile.applink_claim_cancellation(boolean, boolean, uuid),
            mobile.applink_lock_cancellation(uuid, text, uuid),
            mobile.applink_record_cancellation(uuid, text, uuid, boolean, boolean) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.applink_request_opt_out(text),
            mobile.applink_claim_cancellation(boolean, boolean, uuid),
            mobile.applink_lock_cancellation(uuid, text, uuid),
            mobile.applink_record_cancellation(uuid, text, uuid, boolean, boolean)
            TO mobile_runtime;
    """)
    _schedule_reconciliation(", 'CANCEL_PENDING'", "AND s.cancel_claim IS NULL")


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.applink_cancel_command)
               OR EXISTS (SELECT FROM mobile.applink_subscription WHERE state = 'CANCEL_PENDING')
            THEN
                RAISE EXCEPTION 'Cannot downgrade after Pro cancellation commands';
            END IF;
        END
        $$;
        DROP TABLE mobile.applink_cancel_command;
        DROP FUNCTION mobile.applink_request_opt_out(text);
        DROP FUNCTION mobile.applink_claim_cancellation(boolean, boolean, uuid);
        DROP FUNCTION mobile.applink_lock_cancellation(uuid, text, uuid);
        DROP FUNCTION mobile.applink_record_cancellation(uuid, text, uuid, boolean, boolean);
        GRANT EXECUTE ON FUNCTION mobile.applink_confirm_opt_out(text) TO mobile_runtime;
        ALTER TABLE mobile.applink_subscription DROP COLUMN cancel_attempted,
            DROP COLUMN cancel_claim, DROP COLUMN cancel_sms_address;
    """)
    _schedule_reconciliation("")
    _subscription_constraint(_STATES)
