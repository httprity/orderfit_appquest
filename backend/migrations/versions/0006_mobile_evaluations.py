"""Add persisted evaluations, operations, and live_evaluation_id tracking."""

from alembic import op

revision = "0006_mobile_evaluations"
down_revision = "0005_mobile_review_integrity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.evaluation (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            order_id uuid NOT NULL,
            snapshot_id uuid NOT NULL,
            snapshot_hash bytea NOT NULL,
            input_version integer NOT NULL CHECK (input_version >= 1),
            financial_revision integer NOT NULL CHECK (financial_revision >= 1),
            engine_version text NOT NULL,
            reference_input_hash bytea NOT NULL,
            currency text NOT NULL DEFAULT 'BDT' CHECK (currency = 'BDT'),
            decision text NOT NULL CHECK (
                decision IN ('accept_as_is', 'accept_with_changes', 'decline_or_renegotiate')
            ),
            risk_level text NOT NULL CHECK (risk_level IN ('safe', 'conditional', 'unsafe')),
            recommended_option_key text,
            payload jsonb NOT NULL,
            series jsonb NOT NULL,
            evaluated_by uuid NOT NULL REFERENCES mobile.app_user,
            evaluated_at timestamptz NOT NULL DEFAULT now(),
            FOREIGN KEY (business_id, order_id, snapshot_id)
                REFERENCES mobile.input_snapshot (business_id, order_id, id),
            UNIQUE (business_id, id),
            UNIQUE (business_id, order_id, id)
        );
        CREATE INDEX ON mobile.evaluation (business_id, order_id, evaluated_at DESC);

        CREATE TABLE mobile.evaluation_operation (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            order_id uuid NOT NULL,
            snapshot_id uuid NOT NULL,
            actor_id uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            status text NOT NULL CHECK (status IN ('pending', 'running', 'succeeded', 'failed')),
            evaluation_id uuid,
            error_code text,
            error_message text,
            created_at timestamptz NOT NULL DEFAULT now(),
            completed_at timestamptz,
            UNIQUE (business_id, actor_id, command_key),
            FOREIGN KEY (business_id, order_id, snapshot_id)
                REFERENCES mobile.input_snapshot (business_id, order_id, id),
            FOREIGN KEY (business_id, order_id, evaluation_id)
                REFERENCES mobile.evaluation (business_id, order_id, id)
        );
        CREATE INDEX ON mobile.evaluation_operation (business_id, order_id, created_at DESC);

        ALTER TABLE mobile.order_draft
            ADD COLUMN live_evaluation_id uuid,
            ADD CONSTRAINT order_live_evaluation_fk
                FOREIGN KEY (business_id, id, live_evaluation_id)
                REFERENCES mobile.evaluation (business_id, order_id, id);

        CREATE OR REPLACE FUNCTION mobile.bump_financial_revision() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER AS $$
        DECLARE
            target_business uuid := COALESCE(NEW.business_id, OLD.business_id);
        BEGIN
            UPDATE mobile.business
            SET financial_revision = financial_revision + 1
            WHERE id = target_business;
            UPDATE mobile.order_draft
            SET status = 'draft', confirmed_snapshot_id = NULL, live_evaluation_id = NULL
            WHERE business_id = target_business
                AND (status = 'confirmed' OR live_evaluation_id IS NOT NULL);
            RETURN NULL;
        END;
        $$;

        CREATE OR REPLACE FUNCTION mobile.revise_opening_cash() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            NEW.financial_revision := OLD.financial_revision + 1;
            UPDATE mobile.order_draft
            SET status = 'draft', confirmed_snapshot_id = NULL, live_evaluation_id = NULL
            WHERE business_id = OLD.id AND (status = 'confirmed' OR live_evaluation_id IS NOT NULL);
            RETURN NEW;
        END;
        $$;

        ALTER TABLE mobile.evaluation ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.evaluation_operation ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_evaluation ON mobile.evaluation
            FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = evaluation.business_id
            )
        );
        CREATE POLICY create_evaluation ON mobile.evaluation
            FOR INSERT TO mobile_runtime WITH CHECK (
            evaluated_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = evaluation.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );

        CREATE POLICY member_eval_operation ON mobile.evaluation_operation
            FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = evaluation_operation.business_id
            )
        );
        CREATE POLICY create_eval_operation ON mobile.evaluation_operation
            FOR INSERT TO mobile_runtime WITH CHECK (
            actor_id = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = evaluation_operation.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );
        CREATE POLICY update_eval_operation ON mobile.evaluation_operation
            FOR UPDATE TO mobile_runtime
            USING (
                actor_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = evaluation_operation.business_id
                    AND role IN ('owner', 'risk_officer', 'commercial_lead')
                )
            )
            WITH CHECK (
                actor_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = evaluation_operation.business_id
                    AND role IN ('owner', 'risk_officer', 'commercial_lead')
                )
            );

        GRANT SELECT, INSERT ON mobile.evaluation TO mobile_runtime;
        GRANT SELECT, INSERT, UPDATE ON mobile.evaluation_operation TO mobile_runtime;
        GRANT UPDATE (live_evaluation_id) ON mobile.order_draft TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS update_eval_operation ON mobile.evaluation_operation;
        DROP POLICY IF EXISTS create_eval_operation ON mobile.evaluation_operation;
        DROP POLICY IF EXISTS member_eval_operation ON mobile.evaluation_operation;
        DROP POLICY IF EXISTS create_evaluation ON mobile.evaluation;
        DROP POLICY IF EXISTS member_evaluation ON mobile.evaluation;

        CREATE OR REPLACE FUNCTION mobile.bump_financial_revision() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER AS $$
        DECLARE
            target_business uuid := COALESCE(NEW.business_id, OLD.business_id);
        BEGIN
            UPDATE mobile.business
            SET financial_revision = financial_revision + 1
            WHERE id = target_business;
            UPDATE mobile.order_draft
            SET status = 'draft', confirmed_snapshot_id = NULL
            WHERE business_id = target_business AND status = 'confirmed';
            RETURN NULL;
        END;
        $$;

        CREATE OR REPLACE FUNCTION mobile.revise_opening_cash() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            NEW.financial_revision := OLD.financial_revision + 1;
            UPDATE mobile.order_draft
            SET status = 'draft', confirmed_snapshot_id = NULL
            WHERE business_id = OLD.id AND status = 'confirmed';
            RETURN NEW;
        END;
        $$;

        ALTER TABLE mobile.order_draft
            DROP CONSTRAINT IF EXISTS order_live_evaluation_fk,
            DROP COLUMN IF EXISTS live_evaluation_id;
        DROP TABLE IF EXISTS mobile.evaluation_operation;
        DROP TABLE IF EXISTS mobile.evaluation;
    """)
