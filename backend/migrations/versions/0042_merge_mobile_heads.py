"""Join the subscription-check branch (0039) with the SMS branch (0041).

0037-0039 and 0036/0040/0041 both descend from 0035_merge_apparel. A database on
either branch is missing the other branch's objects: the SMS branch lacks
applink_subscription_check, applink_check_window and
applink_link_verified_subscription, which the owner subscription check reads.

The branches are compatible. 0038 adds a one-argument applink_note_unregistered
overload; 0039 drops it and installs the two-argument function with the same
body 0041 installs. Upgrading either branch to this revision by name applies the
missing branch and changes nothing else. After this revision ``alembic heads``
has one entry; deployments still name the target.
"""

revision = "0042_merge_mobile_heads"
down_revision = ("0039_mobile_unregistered_local", "0041_mobile_carrier_stop")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
