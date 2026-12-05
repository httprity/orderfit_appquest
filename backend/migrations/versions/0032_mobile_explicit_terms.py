"""Persist explicit customer terms and typed costs on editable orders."""

from alembic import op

revision = "0032_mobile_explicit_terms"
down_revision = "0031_mobile_records_coverage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.order_draft ADD COLUMN explicit_terms jsonb
            CHECK (explicit_terms IS NULL OR (
                jsonb_typeof(explicit_terms) = 'object'
                AND explicit_terms ? 'payment_terms' AND explicit_terms ? 'costs'
                AND cost_minor IS NULL AND cost_date IS NULL AND payment_days = 0
            ));
        GRANT UPDATE (explicit_terms) ON mobile.order_draft TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.order_draft WHERE explicit_terms IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot downgrade after saving explicit order terms';
            END IF;
        END
        $$;
        ALTER TABLE mobile.order_draft DROP COLUMN explicit_terms;
    """)
