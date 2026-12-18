"""Join the STATUS-reply branch (0043_mobile_status_reply) with the register branch (0044).

0043_mobile_search/0044_mobile_account_recovery and 0043_mobile_status_reply both
descend from 0042_merge_mobile_heads. Production already applied
0043_mobile_status_reply; databases built from the register branch lack
mobile.applink_status_reply_allowed, and the reverse lacks the search indexes and
account-mail tables.

The branches touch disjoint objects. Upgrading either branch to this revision by
name applies the missing branch and changes nothing else. After this revision
``alembic heads`` has one entry; deployments still name the target.
"""

revision = "0045_merge_mobile_heads"
down_revision = ("0043_mobile_status_reply", "0044_mobile_account_recovery")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
