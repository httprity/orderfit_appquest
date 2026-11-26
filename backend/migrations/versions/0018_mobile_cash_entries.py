"""Permit immutable manual obligations and cash correction history."""

from alembic import op

revision = "0018_mobile_cash_entries"
down_revision = "0016_mobile_settlements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.obligation
            ADD COLUMN recorded_by uuid REFERENCES mobile.app_user,
            ADD COLUMN recorded_at timestamptz NOT NULL DEFAULT now(),
            ADD COLUMN command_key uuid,
            ADD COLUMN request_digest bytea,
            ADD COLUMN corrects_obligation_id uuid,
            ADD COLUMN correction_reason text,
            ADD CONSTRAINT obligation_cash_command_key
                UNIQUE (business_id, recorded_by, command_key),
            ADD CONSTRAINT obligation_cash_successor_key
                UNIQUE (business_id, corrects_obligation_id),
            ADD CONSTRAINT obligation_cash_predecessor_fk
                FOREIGN KEY (business_id, corrects_obligation_id)
                REFERENCES mobile.obligation (business_id, id),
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

        CREATE POLICY create_manual_obligation ON mobile.obligation
            FOR INSERT TO mobile_runtime WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND recorded_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND voided_at IS NULL
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = obligation.business_id
                      AND m.role IN ('owner', 'risk_officer')
                )
            );
        GRANT INSERT (recorded_by, command_key, request_digest,
                      corrects_obligation_id, correction_reason)
            ON mobile.obligation TO mobile_runtime;

        CREATE UNIQUE INDEX cash_entry_reversal_key
            ON mobile.cash_posting (business_id, corrects_posting_id)
            WHERE kind = 'cash_entry' AND corrects_posting_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.obligation WHERE recorded_by IS NOT NULL)
               OR EXISTS (SELECT FROM mobile.cash_posting WHERE kind = 'cash_entry') THEN
                RAISE EXCEPTION 'Cannot downgrade with recorded standalone cash entries';
            END IF;
        END;
        $$;
        DROP INDEX mobile.cash_entry_reversal_key;
        DROP POLICY create_manual_obligation ON mobile.obligation;
        ALTER TABLE mobile.obligation
            DROP COLUMN recorded_by,
            DROP COLUMN recorded_at,
            DROP COLUMN command_key,
            DROP COLUMN request_digest,
            DROP COLUMN corrects_obligation_id,
            DROP COLUMN correction_reason;
    """)
