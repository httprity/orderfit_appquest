"""Keep a direct-SMS delivery report with the send that requested it.

0036 stores the carrier request id on the SMS command and the SMS log.
The older delivery-report cleanup kept a report only when an alert row had
the same id, so a direct SMS report could be deleted after one day.
This revision follows 0036 only. It does not apply 0037, 0038, or 0039.
"""

from alembic import op

revision = "0040_mobile_sms_delivery_keep"
down_revision = "0036_mobile_sms_command"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION mobile.applink_record_delivery(
            p_request text, p_status text, p_at timestamp
        )
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            INSERT INTO mobile.applink_delivery_report AS r (request_id, status, reported_at)
            VALUES (p_request, p_status, p_at)
            ON CONFLICT (request_id) DO UPDATE
                SET status = EXCLUDED.status, reported_at = EXCLUDED.reported_at
              WHERE (EXCLUDED.status NOT IN ('UNKNOWN', 'ACCEPTED')
                     AND r.status IN ('UNKNOWN', 'ACCEPTED'))
                 OR ((EXCLUDED.status IN ('UNKNOWN', 'ACCEPTED'))
                      = (r.status IN ('UNKNOWN', 'ACCEPTED'))
                     AND (EXCLUDED.reported_at, EXCLUDED.status) > (r.reported_at, r.status));
            UPDATE mobile.applink_sms_log AS l
               SET delivery_status = r.status
              FROM mobile.applink_delivery_report AS r
             WHERE l.request_id = p_request
               AND r.request_id = p_request
               AND l.direction = 'MT'
               AND (l.delivery_status IS NULL OR l.delivery_status IN ('UNKNOWN', 'ACCEPTED'));
        $$;

        CREATE OR REPLACE FUNCTION mobile.applink_prune_unmatched_delivery()
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            DELETE FROM mobile.applink_delivery_report AS r WHERE r.request_id IN (
                SELECT d.request_id FROM mobile.applink_delivery_report AS d
                 WHERE d.received_at < clock_timestamp() - interval '1 day'
                   AND NOT EXISTS (
                       SELECT FROM mobile.applink_alert AS a
                        WHERE a.request_id = d.request_id
                   )
                   AND NOT EXISTS (
                       SELECT FROM mobile.applink_sms_log AS l
                        WHERE l.request_id = d.request_id
                          AND l.direction = 'MT'
                   )
                   AND NOT EXISTS (
                       SELECT FROM mobile.applink_sms_command AS c
                        WHERE c.request_id = d.request_id
                   )
                 ORDER BY d.received_at LIMIT 100
            );
        $$;
    """)


def downgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION mobile.applink_record_delivery(
            p_request text, p_status text, p_at timestamp
        )
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            INSERT INTO mobile.applink_delivery_report AS r (request_id, status, reported_at)
            VALUES (p_request, p_status, p_at)
            ON CONFLICT (request_id) DO UPDATE
                SET status = EXCLUDED.status, reported_at = EXCLUDED.reported_at
              WHERE (EXCLUDED.status NOT IN ('UNKNOWN', 'ACCEPTED')
                     AND r.status IN ('UNKNOWN', 'ACCEPTED'))
                 OR ((EXCLUDED.status IN ('UNKNOWN', 'ACCEPTED'))
                      = (r.status IN ('UNKNOWN', 'ACCEPTED'))
                     AND (EXCLUDED.reported_at, EXCLUDED.status) > (r.reported_at, r.status));
        $$;

        CREATE OR REPLACE FUNCTION mobile.applink_prune_unmatched_delivery()
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            DELETE FROM mobile.applink_delivery_report AS r WHERE r.request_id IN (
                SELECT d.request_id FROM mobile.applink_delivery_report AS d
                 WHERE d.received_at < clock_timestamp() - interval '1 day'
                   AND NOT EXISTS (SELECT FROM mobile.applink_alert AS a
                                   WHERE a.request_id = d.request_id)
                 ORDER BY d.received_at LIMIT 100
            );
        $$;
    """)
