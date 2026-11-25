"""Create the mobile application's schema."""

from alembic import op

revision = "0001_mobile_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA mobile")


def downgrade() -> None:
    op.execute("DROP SCHEMA mobile RESTRICT")
