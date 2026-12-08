"""Record a carrier UNREGISTERED notice without inventing an SMS destination.

This revision follows 0037 only. It does not apply 0036_mobile_sms_command.
Production must name this revision; ``alembic upgrade head`` stays ambiguous.
"""

from alembic import op

revision = "0038_mobile_unregistered_note"
down_revision = "0037_mobile_subscription_check"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION mobile.applink_note_unregistered(p_subscriber text)
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            WITH candidates AS (
                SELECT s.business_id, s.activation_id
                  FROM mobile.applink_subscription AS s
                 WHERE s.state IN ('REG_PENDING', 'REGISTERED', 'TRIAL', 'TEMPORARY_BLOCKED')
                   AND s.subscriber_id IS NOT NULL
                   AND (s.subscriber_id = p_subscriber OR s.billing_address = CASE
                       WHEN p_subscriber ~ '^tel:[+]?(8801[0-9]{9})$'
                           THEN replace(p_subscriber, '+', '')
                   END)
                 LIMIT 2
            )
            UPDATE mobile.applink_subscription AS s
               SET state = 'CANCEL_PENDING',
                   reconcile_after = clock_timestamp(),
                   updated_at = clock_timestamp(),
                   confirmed_at = NULL
              FROM candidates AS c
             WHERE (SELECT count(*) FROM candidates) = 1
               AND s.business_id = c.business_id
               AND s.activation_id IS NOT DISTINCT FROM c.activation_id;
        $$;
        REVOKE ALL ON FUNCTION mobile.applink_note_unregistered(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.applink_note_unregistered(text) TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION mobile.applink_note_unregistered(text)")
