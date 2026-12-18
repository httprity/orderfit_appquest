"""Index bounded buyer and cash register reads."""

from alembic import op

revision = "0043_mobile_search"
down_revision = "0042_merge_mobile_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE INDEX customer_business_name_id ON mobile.customer (business_id, name, id)")
    op.execute("""
        CREATE INDEX cash_posting_business_register_order
        ON mobile.cash_posting (business_id, effective_date DESC, created_at DESC, id DESC)
    """)


def downgrade() -> None:
    op.execute("DROP INDEX mobile.cash_posting_business_register_order")
    op.execute("DROP INDEX mobile.customer_business_name_id")
