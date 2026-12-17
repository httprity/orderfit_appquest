"""Let the SMS STATUS callback check eligibility through a definer function.

The MO callback has no signed-in user or business, so row-level security on
applink_subscription hid every row from the runtime login and the STATUS reply
was never sent. Like applink_request_opt_out, this function answers one yes/no
question for a carrier address and exposes no subscription data.
"""

from alembic import op

revision = "0043_mobile_status_reply"
down_revision = "0042_merge_mobile_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION mobile.applink_status_reply_allowed(p_source text)
        RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
        SET search_path = pg_catalog, mobile AS $$
            SELECT EXISTS (
                SELECT 1
                  FROM mobile.applink_subscription AS s
                 WHERE s.state IN ('REGISTERED', 'TRIAL')
                   AND s.subscriber_id = p_source
                   AND s.consented_at IS NOT NULL
            );
        $$;
        REVOKE ALL ON FUNCTION mobile.applink_status_reply_allowed(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.applink_status_reply_allowed(text) TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION mobile.applink_status_reply_allowed(text);")
