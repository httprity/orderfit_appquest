"""Add order command receipts and expiring lease/retry tracking on evaluation_operation."""

from alembic import op

revision = "0022_mobile_order_recovery"
down_revision = "0021_mobile_applink"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.order_command (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            order_id uuid NOT NULL,
            actor_id uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            operation text NOT NULL CHECK (operation IN ('update_order', 'reopen_order')),
            request_digest bytea NOT NULL,
            response_payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (business_id, actor_id, command_key),
            FOREIGN KEY (business_id, order_id)
                REFERENCES mobile.order_draft (business_id, id)
        );
        CREATE INDEX ON mobile.order_command (business_id, order_id, created_at DESC);

        ALTER TABLE mobile.order_command ENABLE ROW LEVEL SECURITY;

        CREATE POLICY actor_order_command_select ON mobile.order_command
            FOR SELECT TO mobile_runtime USING (
            actor_id = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = order_command.business_id
            )
        );
        CREATE POLICY actor_order_command_insert ON mobile.order_command
            FOR INSERT TO mobile_runtime WITH CHECK (
            actor_id = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = order_command.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );
        GRANT SELECT, INSERT ON mobile.order_command TO mobile_runtime;

        ALTER TABLE mobile.evaluation_operation
            ADD COLUMN claim_token uuid,
            ADD COLUMN lease_expires_at timestamptz,
            ADD COLUMN attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
            ADD COLUMN max_attempts integer NOT NULL DEFAULT 3 CHECK (max_attempts >= 1);

        DROP POLICY IF EXISTS update_eval_operation ON mobile.evaluation_operation;
        CREATE POLICY update_eval_operation ON mobile.evaluation_operation
            FOR UPDATE TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = evaluation_operation.business_id
                    AND role IN ('owner', 'risk_officer', 'commercial_lead')
                )
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = evaluation_operation.business_id
                    AND role IN ('owner', 'risk_officer', 'commercial_lead')
                )
            );
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS update_eval_operation ON mobile.evaluation_operation;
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

        ALTER TABLE mobile.evaluation_operation
            DROP COLUMN IF EXISTS max_attempts,
            DROP COLUMN IF EXISTS attempt_count,
            DROP COLUMN IF EXISTS lease_expires_at,
            DROP COLUMN IF EXISTS claim_token;

        DROP POLICY IF EXISTS actor_order_command_insert ON mobile.order_command;
        DROP POLICY IF EXISTS actor_order_command_select ON mobile.order_command;
        DROP TABLE IF EXISTS mobile.order_command;
    """)
