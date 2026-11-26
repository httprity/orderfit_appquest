"""Allow signup to insert its transaction-scoped business."""

from alembic import op

revision = "0011_signup_business_policy"
down_revision = "0010_mobile_signup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE POLICY create_signup_business ON mobile.business
            FOR INSERT TO mobile_runtime
            WITH CHECK (
                id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND nullif(current_setting('mobile.user_id', true), '') IS NOT NULL
            );
    """)


def downgrade() -> None:
    op.execute("DROP POLICY create_signup_business ON mobile.business")
