"""Add dated cancellation flows and link cash postings to cancellation flows."""

from alembic import op

revision = "0024_mobile_cancellation_flows"
down_revision = "0023_mobile_order_cancellations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.order_cancellation_flow (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            cancellation_id uuid NOT NULL,
            kind text NOT NULL CHECK (
                kind IN (
                    'advance_refund',
                    'customer_compensation',
                    'supplier_cancellation_charge',
                    'salvage_proceeds'
                )
            ),
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            effective_date date NOT NULL,
            certainty text NOT NULL DEFAULT 'confirmed'
                CHECK (certainty IN ('confirmed', 'expected')),
            note text CHECK (
                note IS NULL OR char_length(btrim(note)) BETWEEN 1 AND 240
            ),
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (business_id, id),
            FOREIGN KEY (business_id, cancellation_id)
                REFERENCES mobile.order_cancellation (business_id, id)
        );
        CREATE INDEX ON mobile.order_cancellation_flow (
            business_id, cancellation_id, effective_date, id
        );

        ALTER TABLE mobile.order_cancellation_flow ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_order_cancellation_flow_read ON mobile.order_cancellation_flow
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = order_cancellation_flow.business_id
                )
            );
        CREATE POLICY cash_manager_cancel_flow_insert ON mobile.order_cancellation_flow
            FOR INSERT TO mobile_runtime WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = order_cancellation_flow.business_id
                      AND m.role IN ('owner', 'risk_officer')
                )
            );

        GRANT SELECT, INSERT ON mobile.order_cancellation_flow TO mobile_runtime;

        CREATE TRIGGER order_cancellation_flow_bump
            AFTER INSERT ON mobile.order_cancellation_flow
            FOR EACH ROW EXECUTE FUNCTION mobile.bump_financial_revision();

        ALTER TABLE mobile.cash_posting DROP CONSTRAINT cash_posting_kind_check;
        ALTER TABLE mobile.cash_posting ADD CONSTRAINT cash_posting_kind_check CHECK (
            kind IN (
                'settlement',
                'unallocated',
                'cash_entry',
                'cheque_clearance',
                'cheque_return',
                'cheque_fee',
                'cancellation_flow'
            )
        );
        ALTER TABLE mobile.cash_posting ADD COLUMN cancellation_flow_id uuid;
        ALTER TABLE mobile.cash_posting ADD CONSTRAINT cash_posting_cancellation_flow_fk
            FOREIGN KEY (business_id, cancellation_flow_id)
            REFERENCES mobile.order_cancellation_flow (business_id, id);
        CREATE INDEX ON mobile.cash_posting (business_id, cancellation_flow_id)
            WHERE cancellation_flow_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.order_cancellation_flow)
               OR EXISTS (
                   SELECT FROM mobile.cash_posting WHERE cancellation_flow_id IS NOT NULL
               ) THEN
                RAISE EXCEPTION 'Cannot downgrade with recorded cancellation flows';
            END IF;
        END;
        $$;
        ALTER TABLE mobile.cash_posting DROP CONSTRAINT IF EXISTS cash_posting_cancellation_flow_fk;
        ALTER TABLE mobile.cash_posting DROP COLUMN IF EXISTS cancellation_flow_id;
        ALTER TABLE mobile.cash_posting DROP CONSTRAINT IF EXISTS cash_posting_kind_check;
        ALTER TABLE mobile.cash_posting ADD CONSTRAINT cash_posting_kind_check CHECK (
            kind IN (
                'settlement',
                'unallocated',
                'cash_entry',
                'cheque_clearance',
                'cheque_return',
                'cheque_fee'
            )
        );
        DROP TRIGGER IF EXISTS order_cancellation_flow_bump ON mobile.order_cancellation_flow;
        DROP TABLE IF EXISTS mobile.order_cancellation_flow;
    """)
