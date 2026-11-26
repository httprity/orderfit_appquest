"""Index the business-scoped draft list."""

from alembic import op

revision = "0003_mobile_order_list"
down_revision = "0002_mobile_identity_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX order_draft_business_date_id "
        "ON mobile.order_draft (business_id, order_date DESC, id DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX mobile.order_draft_business_date_id")
