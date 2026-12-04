"""Preserve accepted schedule line identity and correction lineage."""

from alembic import op

revision = "0034_mobile_accepted_schedule"
down_revision = "0033_mobile_business_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.obligation
            DROP CONSTRAINT obligation_accepted_order_direction_key,
            ADD COLUMN accepted_schedule_line_id text,
            ADD CONSTRAINT obligation_accepted_schedule_line_check CHECK (
                accepted_schedule_line_id IS NULL OR (
                    accepted_order_id IS NOT NULL AND length(accepted_schedule_line_id) > 0
                )
            );

        CREATE UNIQUE INDEX obligation_accepted_schedule_line_key
            ON mobile.obligation (business_id, accepted_order_id, accepted_schedule_line_id)
            WHERE accepted_schedule_line_id IS NOT NULL AND corrects_obligation_id IS NULL;

        ALTER TABLE mobile.obligation
            DROP CONSTRAINT obligation_cash_authority_check,
            ADD CONSTRAINT obligation_cash_authority_check CHECK (
                (recorded_by IS NULL AND command_key IS NULL AND request_digest IS NULL
                 AND corrects_obligation_id IS NULL AND correction_reason IS NULL)
                OR (recorded_by IS NOT NULL AND command_key IS NOT NULL
                    AND request_digest IS NOT NULL
                    AND ((corrects_obligation_id IS NULL AND correction_reason IS NULL
                          AND accepted_order_id IS NULL)
                         OR (corrects_obligation_id IS NOT NULL AND corrects_obligation_id <> id
                             AND correction_reason IS NOT NULL
                             AND length(btrim(correction_reason)) > 0)))
            );

        GRANT INSERT (accepted_schedule_line_id) ON mobile.obligation TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT FROM mobile.obligation WHERE accepted_schedule_line_id IS NOT NULL
                    OR (accepted_order_id IS NOT NULL AND corrects_obligation_id IS NOT NULL)
            ) THEN
                RAISE EXCEPTION 'Cannot downgrade with committed schedule lines or corrections';
            END IF;
        END;
        $$;
        ALTER TABLE mobile.obligation
            DROP COLUMN accepted_schedule_line_id,
            ADD CONSTRAINT obligation_accepted_order_direction_key
                UNIQUE (accepted_order_id, direction),
            DROP CONSTRAINT obligation_cash_authority_check,
            ADD CONSTRAINT obligation_cash_authority_check CHECK (
                (recorded_by IS NULL AND command_key IS NULL AND request_digest IS NULL
                 AND corrects_obligation_id IS NULL AND correction_reason IS NULL)
                OR (recorded_by IS NOT NULL AND command_key IS NOT NULL
                    AND request_digest IS NOT NULL AND accepted_order_id IS NULL
                    AND ((corrects_obligation_id IS NULL AND correction_reason IS NULL)
                         OR (corrects_obligation_id IS NOT NULL AND corrects_obligation_id <> id
                             AND correction_reason IS NOT NULL
                             AND length(btrim(correction_reason)) > 0)))
            );
    """)
