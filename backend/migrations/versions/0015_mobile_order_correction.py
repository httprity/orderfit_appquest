"""Grant column-level UPDATE permissions on order_draft for order correction."""

from alembic import op

revision = "0015_mobile_order_correction"
down_revision = "0014_mobile_order_acceptance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        GRANT UPDATE (
            customer_id, public_ref, order_date, delivery_date,
            payment_days, order_value_minor, cost_date, cost_minor
        ) ON mobile.order_draft TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        REVOKE UPDATE (
            customer_id, public_ref, order_date, delivery_date,
            payment_days, order_value_minor, cost_date, cost_minor
        ) ON mobile.order_draft FROM mobile_runtime;
    """)
