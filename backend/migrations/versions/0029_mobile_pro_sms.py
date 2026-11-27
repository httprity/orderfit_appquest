"""Queue Pro SMS atomically with confirmed business events."""

from alembic import op

revision = "0029_mobile_pro_sms"
down_revision = "0028_mobile_pro_cancellation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.applink_alert (
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            event_id uuid NOT NULL,
            activation_id uuid NOT NULL,
            kind text NOT NULL CHECK (kind IN ('evaluation', 'breach', 'approval')),
            submission text NOT NULL DEFAULT 'queued'
                CHECK (submission IN ('queued', 'uncertain', 'submitted', 'failed', 'suppressed')),
            request_id text UNIQUE,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY (business_id, kind, event_id)
        );
        CREATE INDEX applink_alert_queue ON mobile.applink_alert (created_at)
            WHERE submission = 'queued';
        CREATE TABLE mobile.applink_delivery_report (
            request_id text PRIMARY KEY,
            status text NOT NULL,
            reported_at timestamp NOT NULL,
            received_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX applink_delivery_received ON mobile.applink_delivery_report (received_at);
        ALTER TABLE mobile.applink_alert ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.applink_delivery_report ENABLE ROW LEVEL SECURITY;

        CREATE FUNCTION mobile.applink_queue_alert()
        RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
        DECLARE
            alert_kind text := 'approval';
            previous_breach boolean;
        BEGIN
            IF TG_TABLE_NAME = 'evaluation' THEN
                alert_kind := 'evaluation';
                IF EXISTS (SELECT FROM jsonb_array_elements(NEW.payload #> '{as_is,scenarios}') AS v
                            WHERE v->>'scenario' = 'base'
                              AND v->>'first_breach_date' IS NOT NULL) THEN
                    SELECT EXISTS (
                        SELECT FROM jsonb_array_elements(e.payload #> '{as_is,scenarios}') AS v
                        WHERE v->>'scenario' = 'base' AND v->>'first_breach_date' IS NOT NULL
                    ) INTO previous_breach
                    FROM mobile.evaluation AS e
                    WHERE e.business_id = NEW.business_id AND e.order_id = NEW.order_id
                      AND e.id <> NEW.id
                    ORDER BY e.evaluated_at DESC, e.id DESC LIMIT 1;
                    IF NOT coalesce(previous_breach, false) THEN
                        alert_kind := 'breach';
                    END IF;
                END IF;
            END IF;

            INSERT INTO mobile.applink_alert (business_id, event_id, activation_id, kind)
            SELECT NEW.business_id, NEW.id, s.activation_id, alert_kind
              FROM mobile.applink_subscription AS s
             WHERE s.business_id = NEW.business_id
               AND s.state IN ('REGISTERED', 'TRIAL') AND s.confirmed_at IS NOT NULL
               AND s.consented_at IS NOT NULL AND s.activation_id IS NOT NULL
               AND s.subscriber_id IS NOT NULL AND s.cancel_sms_address IS NULL
            ON CONFLICT DO NOTHING;
            RETURN NEW;
        END;
        $$;

        CREATE TRIGGER applink_evaluation_alert AFTER INSERT ON mobile.evaluation
            FOR EACH ROW EXECUTE FUNCTION mobile.applink_queue_alert();
        CREATE TRIGGER applink_approval_alert AFTER INSERT ON mobile.action_bundle
            FOR EACH ROW EXECUTE FUNCTION mobile.applink_queue_alert();

        CREATE FUNCTION mobile.applink_claim_alert()
        RETURNS TABLE (business_id uuid, event_id uuid, kind text)
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            WITH candidate AS (
                SELECT a.business_id, a.event_id, a.kind FROM mobile.applink_alert AS a
                 WHERE a.submission = 'queued'
                 ORDER BY a.created_at, a.business_id, a.event_id, a.kind
                 LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            UPDATE mobile.applink_alert AS a SET submission = 'uncertain'
              FROM candidate AS c
             WHERE (a.business_id, a.event_id, a.kind) = (c.business_id, c.event_id, c.kind)
            RETURNING a.business_id, a.event_id, a.kind;
        $$;

        CREATE FUNCTION mobile.applink_alert_destination(p_business uuid, p_event uuid, p_kind text)
        RETURNS text LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            SELECT s.subscriber_id
              FROM mobile.applink_subscription AS s
              JOIN mobile.applink_alert AS a
                ON a.business_id = s.business_id AND a.activation_id = s.activation_id
             WHERE a.business_id = p_business AND a.event_id = p_event AND a.kind = p_kind
               AND a.submission = 'uncertain' AND s.state IN ('REGISTERED', 'TRIAL')
               AND s.confirmed_at IS NOT NULL AND s.consented_at IS NOT NULL
               AND s.cancel_sms_address IS NULL
             FOR UPDATE OF s;
        $$;

        CREATE FUNCTION mobile.applink_finish_alert(
            p_business uuid, p_event uuid, p_kind text, p_submission text, p_request text
        ) RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            UPDATE mobile.applink_alert
               SET submission = p_submission, request_id = p_request
             WHERE business_id = p_business AND event_id = p_event AND kind = p_kind
               AND submission = 'uncertain'
               AND ((p_submission = 'submitted' AND p_request IS NOT NULL)
                   OR (p_submission IN ('failed', 'uncertain'))
                   OR (p_submission = 'suppressed' AND p_request IS NULL));
        $$;

        CREATE FUNCTION mobile.applink_record_delivery(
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

        CREATE FUNCTION mobile.applink_prune_unmatched_delivery()
        RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, mobile AS $$
            DELETE FROM mobile.applink_delivery_report AS r WHERE r.request_id IN (
                SELECT d.request_id FROM mobile.applink_delivery_report AS d
                 WHERE d.received_at < clock_timestamp() - interval '1 day'
                   AND NOT EXISTS (SELECT FROM mobile.applink_alert AS a
                                   WHERE a.request_id = d.request_id)
                 ORDER BY d.received_at LIMIT 100
            );
        $$;

        REVOKE ALL ON FUNCTION mobile.applink_prune_unmatched_delivery(),
            mobile.applink_queue_alert(), mobile.applink_claim_alert(),
            mobile.applink_alert_destination(uuid, uuid, text),
            mobile.applink_finish_alert(uuid, uuid, text, text, text),
            mobile.applink_record_delivery(text, text, timestamp) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.applink_prune_unmatched_delivery(),
            mobile.applink_claim_alert(),
            mobile.applink_alert_destination(uuid, uuid, text),
            mobile.applink_finish_alert(uuid, uuid, text, text, text),
            mobile.applink_record_delivery(text, text, timestamp) TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER applink_approval_alert ON mobile.action_bundle;
        DROP TRIGGER applink_evaluation_alert ON mobile.evaluation;
        DROP FUNCTION mobile.applink_prune_unmatched_delivery(),
            mobile.applink_queue_alert(), mobile.applink_claim_alert(),
            mobile.applink_alert_destination(uuid, uuid, text),
            mobile.applink_finish_alert(uuid, uuid, text, text, text),
            mobile.applink_record_delivery(text, text, timestamp);
        DROP TABLE mobile.applink_delivery_report, mobile.applink_alert;
    """)
