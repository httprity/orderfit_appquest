"""Record direct SMS commands before carrier contact.

PENDING is claimed before the HTTP call. UNKNOWN and a stale PENDING are never
resent by the application. An authorized database session can record the outcome
it established out of band. Carrier acceptance is not delivery confirmation.
"""

from alembic import op

revision = "0036_mobile_sms_command"
down_revision = "0035_merge_apparel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.applink_sms_attempt (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES mobile.app_user ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX applink_sms_attempt_user
            ON mobile.applink_sms_attempt (business_id, user_id, created_at);
        CREATE INDEX applink_sms_attempt_business
            ON mobile.applink_sms_attempt (business_id, created_at);
        ALTER TABLE mobile.applink_sms_attempt ENABLE ROW LEVEL SECURITY;

        CREATE FUNCTION mobile.applink_claim_sms_attempt(p_business uuid, p_user uuid)
        RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, mobile
        AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT FROM mobile.membership
                 WHERE business_id = p_business
                   AND user_id = p_user
                   AND role IN ('owner', 'risk_officer')
            ) THEN
                RETURN false;
            END IF;
            PERFORM pg_advisory_xact_lock(hashtextextended('applink-sms:' || p_business::text, 0));
            IF (
                SELECT count(*) FROM mobile.applink_sms_attempt
                 WHERE business_id = p_business
                   AND user_id = p_user
                   AND created_at > clock_timestamp() - interval '10 minutes'
            ) >= 5 THEN
                RETURN false;
            END IF;
            IF (
                SELECT count(*) FROM mobile.applink_sms_attempt
                 WHERE business_id = p_business
                   AND created_at > clock_timestamp() - interval '1 hour'
            ) >= 20 THEN
                RETURN false;
            END IF;
            INSERT INTO mobile.applink_sms_attempt (id, business_id, user_id)
            VALUES (gen_random_uuid(), p_business, p_user);
            RETURN true;
        END;
        $$;

        CREATE TABLE mobile.applink_sms_command (
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES mobile.app_user ON DELETE CASCADE,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            subscriber_id text NOT NULL,
            masked_address text NOT NULL,
            state text NOT NULL DEFAULT 'PENDING' CHECK (
                state IN ('PENDING', 'ACCEPTED', 'REJECTED', 'UNKNOWN')
            ),
            request_id text,
            carrier_status text,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            resolved_at timestamptz,
            PRIMARY KEY (business_id, user_id, command_key),
            CHECK (
                state <> 'ACCEPTED'
                OR (request_id IS NOT NULL AND char_length(btrim(request_id)) BETWEEN 1 AND 200)
            ),
            CHECK (carrier_status IS NULL OR char_length(carrier_status) <= 40)
        );
        CREATE INDEX applink_sms_command_unresolved
            ON mobile.applink_sms_command (business_id, created_at)
            WHERE state IN ('PENDING', 'UNKNOWN');
        ALTER TABLE mobile.applink_sms_command ENABLE ROW LEVEL SECURITY;

        CREATE POLICY applink_sms_command_read ON mobile.applink_sms_command
            FOR SELECT TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                     WHERE m.business_id = applink_sms_command.business_id
                       AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                       AND m.role IN ('owner', 'risk_officer')
                )
            );
        CREATE POLICY applink_sms_command_write ON mobile.applink_sms_command
            FOR INSERT TO mobile_runtime
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                     WHERE m.business_id = applink_sms_command.business_id
                       AND m.user_id = applink_sms_command.user_id
                       AND m.role IN ('owner', 'risk_officer')
                )
            );
        CREATE POLICY applink_sms_command_update ON mobile.applink_sms_command
            FOR UPDATE TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                     WHERE m.business_id = applink_sms_command.business_id
                       AND m.user_id = applink_sms_command.user_id
                       AND m.role IN ('owner', 'risk_officer')
                )
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                     WHERE m.business_id = applink_sms_command.business_id
                       AND m.user_id = applink_sms_command.user_id
                       AND m.role IN ('owner', 'risk_officer')
                )
            );
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_sms_command TO mobile_runtime;

        CREATE FUNCTION mobile.applink_unresolved_sms_commands()
        RETURNS TABLE (
            business_id uuid,
            user_id uuid,
            command_key uuid,
            state text,
            masked_address text,
            request_id text,
            carrier_status text,
            created_at timestamptz
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, mobile
        AS $$
            SELECT business_id, user_id, command_key, state, masked_address,
                   request_id, carrier_status, created_at
              FROM mobile.applink_sms_command
             WHERE state IN ('PENDING', 'UNKNOWN')
             ORDER BY created_at;
        $$;

        CREATE FUNCTION mobile.resolve_applink_sms_command(
            p_business uuid,
            p_user uuid,
            p_command uuid,
            p_outcome text,
            p_request_id text
        ) RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, mobile
        AS $$
        DECLARE
            current_state text;
            current_age interval;
            masked text;
        BEGIN
            IF p_outcome NOT IN ('ACCEPTED', 'REJECTED') THEN
                RETURN false;
            END IF;
            IF p_outcome = 'ACCEPTED' AND (
                p_request_id IS NULL OR char_length(btrim(p_request_id)) NOT BETWEEN 1 AND 200
            ) THEN
                RETURN false;
            END IF;
            SELECT state, clock_timestamp() - created_at, masked_address
              INTO current_state, current_age, masked
              FROM mobile.applink_sms_command
             WHERE business_id = p_business
               AND user_id = p_user
               AND command_key = p_command
             FOR UPDATE;
            IF NOT FOUND OR current_state NOT IN ('PENDING', 'UNKNOWN') THEN
                RETURN false;
            END IF;
            IF current_state = 'PENDING' AND current_age < interval '60 seconds' THEN
                RETURN false;
            END IF;
            UPDATE mobile.applink_sms_command
               SET state = p_outcome,
                   request_id = CASE
                       WHEN p_outcome = 'ACCEPTED' THEN btrim(p_request_id)
                       ELSE request_id
                   END,
                   updated_at = clock_timestamp(),
                   resolved_at = clock_timestamp()
             WHERE business_id = p_business
               AND user_id = p_user
               AND command_key = p_command
               AND state = current_state;
            IF p_outcome = 'ACCEPTED' THEN
                INSERT INTO mobile.applink_sms_log (
                    id, business_id, direction, request_id, masked_address, delivery_status
                )
                SELECT gen_random_uuid(), p_business, 'MT', btrim(p_request_id), masked, NULL
                 WHERE NOT EXISTS (
                    SELECT FROM mobile.applink_sms_log
                     WHERE business_id = p_business
                       AND request_id = btrim(p_request_id)
                       AND direction = 'MT'
                 );
            END IF;
            RETURN true;
        END;
        $$;

        REVOKE ALL ON FUNCTION mobile.applink_claim_sms_attempt(uuid, uuid) FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.applink_unresolved_sms_commands() FROM PUBLIC;
        REVOKE ALL ON FUNCTION mobile.resolve_applink_sms_command(uuid, uuid, uuid, text, text)
            FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.applink_claim_sms_attempt(uuid, uuid) TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION IF EXISTS mobile.resolve_applink_sms_command(uuid, uuid, uuid, text, text);
        DROP FUNCTION IF EXISTS mobile.applink_unresolved_sms_commands();
        DROP FUNCTION IF EXISTS mobile.applink_claim_sms_attempt(uuid, uuid);
        DROP TABLE IF EXISTS mobile.applink_sms_command;
        DROP TABLE IF EXISTS mobile.applink_sms_attempt;
    """)
