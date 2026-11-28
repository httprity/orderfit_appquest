"""Bind decision report charges to saved tenant-owned revisions."""

from alembic import op

revision = "0030_mobile_decision_reports"
down_revision = "0029_mobile_pro_sms"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.applink_charge
            ADD COLUMN evaluation_id uuid,
            ADD COLUMN billing_activation_id uuid,
            ADD COLUMN consent_version text,
            ADD COLUMN otp_attempts integer NOT NULL DEFAULT 0 CHECK (otp_attempts BETWEEN 0 AND 5),
            ADD UNIQUE (business_id, charge_id),
            ADD FOREIGN KEY (business_id, evaluation_id)
                REFERENCES mobile.evaluation (business_id, id);
        CREATE UNIQUE INDEX applink_report_revision
            ON mobile.applink_charge (business_id, evaluation_id)
            WHERE evaluation_id IS NOT NULL AND state <> 'FAILED';
        ALTER POLICY charge_manager_write ON mobile.applink_charge
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_charge.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role = 'owner'
                )
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_charge.business_id
                      AND m.user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                      AND m.role = 'owner'
                )
            );
        CREATE TABLE mobile.applink_report_command (
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            charge_id text NOT NULL,
            kind text NOT NULL CHECK (kind IN ('start', 'otp')),
            request_digest bytea NOT NULL,
            invalid_otp boolean NOT NULL DEFAULT false,
            PRIMARY KEY (business_id, user_id, kind, command_key),
            FOREIGN KEY (business_id, charge_id)
                REFERENCES mobile.applink_charge (business_id, charge_id) ON DELETE CASCADE
        );
        ALTER TABLE mobile.applink_report_command ENABLE ROW LEVEL SECURITY;
        CREATE POLICY report_command_owner ON mobile.applink_report_command TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = applink_report_command.business_id
                      AND m.user_id = applink_report_command.user_id
                      AND m.role = 'owner'
                )
            );
        GRANT SELECT, INSERT, UPDATE ON mobile.applink_report_command TO mobile_runtime;
        CREATE INDEX applink_report_settlement_due
            ON mobile.applink_webhook_event (received_at)
            WHERE kind = 'report_settlement' AND status = 'PENDING';
        DROP FUNCTION mobile.reconcile_applink_charge(text, text, text, text, text);
        CREATE FUNCTION mobile.process_applink_report_settlements() RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = mobile, pg_catalog
        AS $$
        DECLARE
            event record;
            evidence jsonb;
            reason text;
        BEGIN
            FOR event IN
                SELECT id, payload FROM mobile.applink_webhook_event
                 WHERE kind = 'report_settlement' AND status = 'PENDING'
                 ORDER BY received_at LIMIT 25 FOR UPDATE SKIP LOCKED
            LOOP
                evidence := event.payload;
                reason := 'CHARGE_RECONCILIATION_REQUIRED';
                IF evidence->>'statusCode' = 'S1000'
                   AND evidence->>'currency' = 'BDT'
                   AND evidence->>'paidAmount' ~ '^[0-9]{1,8}([.][0-9]{1,2})?$'
                   AND evidence->>'TotalAmount' ~ '^[0-9]{1,8}([.][0-9]{1,2})?$'
                   AND evidence->>'balanceDue' ~ '^0+([.]0{1,2})?$' THEN
                    UPDATE mobile.applink_charge
                       SET state = 'PAID', paid_amount_bdt = evidence->>'paidAmount',
                           balance_due_bdt = '0', settled_at = clock_timestamp(),
                           updated_at = clock_timestamp(),
                           internal_trx_id = coalesce(internal_trx_id, evidence->>'internalTrxId')
                     WHERE external_trx_id = evidence->>'externalTrxId'
                       AND evaluation_id IS NOT NULL
                       AND state IN ('SUBMITTED', 'UNKNOWN')
                       AND (internal_trx_id IS NULL OR internal_trx_id = evidence->>'internalTrxId')
                       AND amount_bdt::numeric = (evidence->>'paidAmount')::numeric
                       AND amount_bdt::numeric = (evidence->>'TotalAmount')::numeric;
                    IF FOUND OR EXISTS (
                        SELECT FROM mobile.applink_charge
                         WHERE external_trx_id = evidence->>'externalTrxId'
                           AND evaluation_id IS NOT NULL AND state = 'PAID'
                           AND internal_trx_id = evidence->>'internalTrxId'
                           AND amount_bdt::numeric = (evidence->>'paidAmount')::numeric
                           AND amount_bdt::numeric = (evidence->>'TotalAmount')::numeric
                    ) THEN
                        reason := NULL;
                    END IF;
                END IF;
                UPDATE mobile.applink_webhook_event
                   SET status = CASE WHEN reason IS NULL THEN 'PROCESSED' ELSE 'FAILED' END,
                       error = reason, processed_at = clock_timestamp()
                 WHERE id = event.id;
            END LOOP;
        END;
        $$;
        REVOKE ALL ON FUNCTION mobile.process_applink_report_settlements() FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION mobile.process_applink_report_settlements() TO mobile_runtime;
    """)


def downgrade() -> None:
    raise RuntimeError("Decision report purchase evidence requires a forward migration.")
