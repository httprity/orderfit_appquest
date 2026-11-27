"""Add recorded order cancellations and affected obligation statuses."""

from alembic import op

revision = "0023_mobile_order_cancellations"
down_revision = "0022_mobile_order_recovery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.order_cancellation (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            order_id uuid NOT NULL,
            revision integer NOT NULL CHECK (revision > 0),
            cancellation_date date NOT NULL,
            evidence text NOT NULL CHECK (char_length(btrim(evidence)) BETWEEN 1 AND 500),
            correction_reason text CHECK (
                correction_reason IS NULL
                OR char_length(btrim(correction_reason)) BETWEEN 1 AND 240
            ),
            advance_outcome text NOT NULL DEFAULT 'retained'
                CHECK (advance_outcome IN ('retained', 'refunded')),
            unrecovered_spend text NOT NULL DEFAULT 'open'
                CHECK (unrecovered_spend IN ('open', 'partly_written_off', 'written_off')),
            written_off_amount_minor bigint CHECK (
                written_off_amount_minor IS NULL OR written_off_amount_minor >= 0
            ),
            recorded_by uuid NOT NULL REFERENCES mobile.app_user,
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            UNIQUE (business_id, id),
            UNIQUE (business_id, order_id, revision),
            UNIQUE (business_id, recorded_by, command_key),
            FOREIGN KEY (business_id, order_id)
                REFERENCES mobile.order_acceptance (business_id, order_id)
        );
        CREATE INDEX ON mobile.order_cancellation (business_id, order_id, revision DESC);

        CREATE TABLE mobile.order_cancellation_status (
            business_id uuid NOT NULL,
            cancellation_id uuid NOT NULL,
            obligation_id uuid NOT NULL,
            status text NOT NULL CHECK (status IN ('settled', 'unpaid', 'committed', 'avoided')),
            PRIMARY KEY (business_id, cancellation_id, obligation_id),
            FOREIGN KEY (business_id, cancellation_id)
                REFERENCES mobile.order_cancellation (business_id, id),
            FOREIGN KEY (business_id, obligation_id)
                REFERENCES mobile.obligation (business_id, id)
        );

        ALTER TABLE mobile.order_cancellation ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.order_cancellation_status ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_order_cancellation_read ON mobile.order_cancellation
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = order_cancellation.business_id
                )
            );
        CREATE POLICY cash_manager_order_cancellation_insert ON mobile.order_cancellation
            FOR INSERT TO mobile_runtime WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND recorded_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = order_cancellation.business_id
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        CREATE POLICY member_order_cancellation_status_read ON mobile.order_cancellation_status
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = order_cancellation_status.business_id
                )
            );
        CREATE POLICY cash_manager_cancel_status_insert ON mobile.order_cancellation_status
            FOR INSERT TO mobile_runtime WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = order_cancellation_status.business_id
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        GRANT SELECT, INSERT ON mobile.order_cancellation, mobile.order_cancellation_status
            TO mobile_runtime;

        CREATE TRIGGER order_cancellation_bump
            AFTER INSERT ON mobile.order_cancellation
            FOR EACH ROW EXECUTE FUNCTION mobile.bump_financial_revision();
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.order_cancellation) THEN
                RAISE EXCEPTION 'Cannot downgrade with recorded order cancellations';
            END IF;
        END;
        $$;
        DROP TRIGGER IF EXISTS order_cancellation_bump ON mobile.order_cancellation;
        DROP TABLE IF EXISTS mobile.order_cancellation_status;
        DROP TABLE IF EXISTS mobile.order_cancellation;
    """)
