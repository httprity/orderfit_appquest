"""Join the apparel branch (0031_apparel) with the release chain (0034).

Both branches start at 0030 and touch disjoint columns, grants and triggers, so this
revision changes nothing. A database that applied either branch upgrades to here.
"""

revision = "0035_merge_apparel"
down_revision = ("0031_apparel", "0034_mobile_accepted_schedule")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
