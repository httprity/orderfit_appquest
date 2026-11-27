"""Track post-cancellation cheque clearance reconciliation."""

from alembic import op

revision = "0024_mobile_cheque_reconcile"
down_revision = "0023_mobile_order_cancellations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.cheque_transition
            ADD COLUMN post_cancellation_reconciliation_required boolean NOT NULL DEFAULT false,
            ADD CONSTRAINT cheque_transition_business_cheque_id_key
                UNIQUE (business_id, cheque_id, id);

        CREATE TABLE mobile.cheque_reconciliation (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            cheque_id uuid NOT NULL,
            transition_id uuid NOT NULL,
            note text CHECK (
                note IS NULL OR char_length(btrim(note)) BETWEEN 1 AND 240
            ),
            reconciled_by uuid NOT NULL REFERENCES mobile.app_user,
            reconciled_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            UNIQUE (business_id, cheque_id, transition_id),
            UNIQUE (business_id, reconciled_by, command_key),
            FOREIGN KEY (business_id, cheque_id, transition_id)
                REFERENCES mobile.cheque_transition (business_id, cheque_id, id)
        );
        CREATE INDEX ON mobile.cheque_reconciliation (business_id, cheque_id);

        ALTER TABLE mobile.cheque_reconciliation ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_cheque_reconciliation_read ON mobile.cheque_reconciliation
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = cheque_reconciliation.business_id
                )
            );
        CREATE POLICY cash_manager_cheque_reconciliation_insert ON mobile.cheque_reconciliation
            FOR INSERT TO mobile_runtime WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND reconciled_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = cheque_reconciliation.business_id
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        GRANT SELECT, INSERT ON mobile.cheque_reconciliation TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.cheque_reconciliation)
               OR EXISTS (
                   SELECT FROM mobile.cheque_transition
                   WHERE post_cancellation_reconciliation_required
               ) THEN
                RAISE EXCEPTION 'Cannot downgrade with post-cancellation cheque reconciliations';
            END IF;
        END;
        $$;
        DROP TABLE IF EXISTS mobile.cheque_reconciliation;
        ALTER TABLE mobile.cheque_transition
            DROP CONSTRAINT IF EXISTS cheque_transition_business_cheque_id_key,
            DROP COLUMN IF EXISTS post_cancellation_reconciliation_required;
    """)
