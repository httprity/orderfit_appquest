"""Record cash coverage and persist withheld evaluations."""

from alembic import op

revision = "0031_mobile_records_coverage"
down_revision = "0030_mobile_decision_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.business
            ADD COLUMN records_complete_through date
                CHECK (records_complete_through BETWEEN DATE '2000-01-01' AND DATE '2100-12-31'),
            ADD COLUMN records_coverage_recorded_by uuid REFERENCES mobile.app_user,
            ADD COLUMN records_coverage_recorded_at timestamptz,
            ADD CONSTRAINT records_coverage_attribution CHECK (
                (records_coverage_recorded_by IS NULL) = (records_coverage_recorded_at IS NULL)
                AND (records_complete_through IS NULL OR records_coverage_recorded_by IS NOT NULL)
            );

        GRANT UPDATE (records_complete_through, records_coverage_recorded_by,
                      records_coverage_recorded_at) ON mobile.business TO mobile_runtime;

        CREATE FUNCTION mobile.revise_records_coverage() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF current_user = 'mobile_runtime' AND (
                NEW.records_coverage_recorded_by IS DISTINCT FROM
                    nullif(current_setting('mobile.user_id', true), '')::uuid
                OR NOT EXISTS (
                    SELECT FROM mobile.membership WHERE business_id = OLD.id
                    AND user_id = NEW.records_coverage_recorded_by AND role = 'owner'
                )
            ) THEN
                RAISE insufficient_privilege USING MESSAGE = 'Only an owner can record coverage';
            END IF;
            IF NEW.records_complete_through IS DISTINCT FROM OLD.records_complete_through THEN
                NEW.financial_revision := OLD.financial_revision + 1;
                UPDATE mobile.order_draft
                SET status = 'draft', confirmed_snapshot_id = NULL, live_evaluation_id = NULL
                WHERE business_id = OLD.id AND status = 'confirmed';
            END IF;
            RETURN NEW;
        END;
        $$;

        CREATE TRIGGER records_coverage_revision_bump
            BEFORE UPDATE OF records_complete_through, records_coverage_recorded_by,
                records_coverage_recorded_at ON mobile.business
            FOR EACH ROW EXECUTE FUNCTION mobile.revise_records_coverage();

        ALTER TABLE mobile.evaluation
            DROP CONSTRAINT evaluation_decision_check,
            DROP CONSTRAINT evaluation_risk_level_check,
            ADD CONSTRAINT evaluation_decision_check CHECK (
                decision IN (
                    'accept_as_is', 'accept_with_changes', 'decline_or_renegotiate', 'needs_input'
                )
            ),
            ADD CONSTRAINT evaluation_risk_level_check CHECK (
                risk_level IN ('safe', 'conditional', 'unsafe', 'review')
                AND (decision = 'needs_input') = (risk_level = 'review')
            );
    """)


def downgrade() -> None:
    # Existing review evidence must be retained. The old checks reject a downgrade
    # once a withheld evaluation exists, rather than rewriting a recorded decision.
    op.execute("""
        ALTER TABLE mobile.evaluation
            DROP CONSTRAINT evaluation_decision_check,
            DROP CONSTRAINT evaluation_risk_level_check,
            ADD CONSTRAINT evaluation_decision_check CHECK (
                decision IN ('accept_as_is', 'accept_with_changes', 'decline_or_renegotiate')
            ),
            ADD CONSTRAINT evaluation_risk_level_check CHECK (
                risk_level IN ('safe', 'conditional', 'unsafe')
            );
        DROP TRIGGER records_coverage_revision_bump ON mobile.business;
        DROP FUNCTION mobile.revise_records_coverage();
        ALTER TABLE mobile.business
            DROP COLUMN records_complete_through,
            DROP COLUMN records_coverage_recorded_by,
            DROP COLUMN records_coverage_recorded_at;
    """)
