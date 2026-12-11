"""Audit owner subscription lookups without applying the SMS command migration.

Revision 0036_mobile_sms_command is a sibling of this revision. Both descend from
0035_merge_apparel. Upgrading to this revision does not run 0036. ``alembic upgrade head``
is ambiguous until those branches are merged; production must name this revision.
"""

from alembic import op

revision = "0037_mobile_subscription_check"
down_revision = "0035_merge_apparel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.applink_subscription_check (
            check_id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES mobile.app_user ON DELETE CASCADE,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            address_digest bytea NOT NULL,
            masked_address text NOT NULL,
            state text NOT NULL CHECK (
                state IN ('PENDING', 'VERIFIED', 'UNKNOWN', 'REJECTED', 'UNPROVEN')
            ),
            carrier_status text,
            entry_status_code text,
            observed_amount text,
            observed_charged_at text,
            number_type text,
            returned_subscriber_id text,
            result_code text,
            response jsonb,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            completed_at timestamptz,
            UNIQUE (business_id, user_id, command_key)
        );
        CREATE INDEX applink_subscription_check_business
            ON mobile.applink_subscription_check (business_id, completed_at);
        ALTER TABLE mobile.applink_subscription_check ENABLE ROW LEVEL SECURITY;
        CREATE POLICY applink_check_owner ON mobile.applink_subscription_check
            FOR ALL TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                     WHERE m.business_id = applink_subscription_check.business_id
                       AND m.user_id = applink_subscription_check.user_id
                       AND m.role = 'owner'
                )
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                     WHERE m.business_id = applink_subscription_check.business_id
                       AND m.user_id = applink_subscription_check.user_id
                       AND m.role = 'owner'
                )
            );
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_subscription_check TO mobile_runtime;

        CREATE TABLE mobile.applink_check_window (
            scope bytea NOT NULL,
            starts_at timestamptz NOT NULL,
            attempts integer NOT NULL,
            PRIMARY KEY (scope, starts_at)
        );
        CREATE INDEX ON mobile.applink_check_window (starts_at);
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_check_window TO mobile_runtime;

        CREATE FUNCTION mobile.applink_link_verified_subscription(
            p_business uuid,
            p_user uuid,
            p_billing text,
            p_subscriber text,
            p_state text,
            p_display text
        ) RETURNS text
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, mobile
        AS $$
        DECLARE
            current_row mobile.applink_subscription%ROWTYPE;
        BEGIN
            IF p_state NOT IN ('REGISTERED', 'TRIAL')
                OR p_billing !~ '^tel:8801[0-9]{9}$'
                OR p_subscriber !~ '^tel:[^[:space:]]{1,200}$'
                OR p_display IS NULL
                OR char_length(p_display) NOT BETWEEN 1 AND 32
            THEN
                RETURN 'REJECTED';
            END IF;
            IF NOT EXISTS (
                SELECT FROM mobile.membership
                 WHERE business_id = p_business AND user_id = p_user AND role = 'owner'
            ) THEN
                RETURN 'FORBIDDEN';
            END IF;
            IF NOT EXISTS (
                SELECT FROM mobile.applink_otp_attempt
                 WHERE business_id = p_business
                   AND user_id = p_user
                   AND subscriber_id = p_billing
                   AND (verified_at IS NOT NULL OR phase = 'SUBMITTED')
            ) THEN
                RETURN 'UNPROVEN';
            END IF;

            PERFORM pg_advisory_xact_lock(hashtextextended('applink-sub:' || p_business::text, 0));
            SELECT * INTO current_row
              FROM mobile.applink_subscription
             WHERE business_id = p_business
             FOR UPDATE;

            IF FOUND THEN
                IF current_row.state = 'CANCEL_PENDING'
                    OR (
                        current_row.state = 'INITIAL'
                        AND current_row.billing_address IS DISTINCT FROM p_billing
                    )
                    OR (
                        current_row.state NOT IN ('NOT_LINKED', 'UNREGISTERED')
                        AND current_row.billing_address IS NOT NULL
                        AND current_row.billing_address IS DISTINCT FROM p_billing
                    )
                    OR (
                        current_row.state NOT IN ('NOT_LINKED', 'UNREGISTERED')
                        AND current_row.subscriber_id IS NOT NULL
                        AND current_row.subscriber_id IS DISTINCT FROM p_subscriber
                    )
                THEN
                    RETURN 'PENDING';
                END IF;
                BEGIN
                    UPDATE mobile.applink_subscription
                       SET state = p_state,
                           subscriber_id = p_subscriber,
                           billing_address = p_billing,
                           msisdn_display = p_display,
                           confirmed_at = clock_timestamp(),
                           reconcile_after = clock_timestamp() + interval '15 minutes',
                           updated_at = clock_timestamp()
                     WHERE business_id = p_business;
                EXCEPTION WHEN unique_violation THEN
                    RETURN 'RESERVED';
                END;
                RETURN 'LINKED';
            END IF;

            BEGIN
                INSERT INTO mobile.applink_subscription (
                    business_id, state, subscriber_id, billing_address, msisdn_display,
                    confirmed_at, reconcile_after
                ) VALUES (
                    p_business, p_state, p_subscriber, p_billing, p_display,
                    clock_timestamp(), clock_timestamp() + interval '15 minutes'
                );
            EXCEPTION WHEN unique_violation THEN
                RETURN 'RESERVED';
            END;
            RETURN 'LINKED';
        END;
        $$;

        REVOKE ALL ON FUNCTION mobile.applink_link_verified_subscription(
            uuid, uuid, text, text, text, text
        ) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.applink_link_verified_subscription(
            uuid, uuid, text, text, text, text
        ) TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION IF EXISTS mobile.applink_link_verified_subscription(
            uuid, uuid, text, text, text, text
        );
        DROP TABLE IF EXISTS mobile.applink_check_window;
        DROP TABLE IF EXISTS mobile.applink_subscription_check;
    """)
