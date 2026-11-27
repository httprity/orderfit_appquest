"""Add corrects_cancellation_id chain to mobile.order_cancellation."""

from alembic import op

revision = "0025_mobile_cancel_corrections"
down_revision = "0024_mobile_cancellation_flows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.order_cancellation
            ADD COLUMN corrects_cancellation_id uuid;
        ALTER TABLE mobile.order_cancellation
            ADD CONSTRAINT order_cancellation_corrects_fk
            FOREIGN KEY (business_id, corrects_cancellation_id)
            REFERENCES mobile.order_cancellation (business_id, id);
        CREATE UNIQUE INDEX order_cancellation_corrects_uniq
            ON mobile.order_cancellation (business_id, corrects_cancellation_id)
            WHERE corrects_cancellation_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT FROM mobile.order_cancellation WHERE corrects_cancellation_id IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'Cannot downgrade with cancellation corrections';
            END IF;
        END;
        $$;
        DROP INDEX IF EXISTS mobile.order_cancellation_corrects_uniq;
        ALTER TABLE mobile.order_cancellation
            DROP CONSTRAINT IF EXISTS order_cancellation_corrects_fk;
        ALTER TABLE mobile.order_cancellation
            DROP COLUMN IF EXISTS corrects_cancellation_id;
    """)
