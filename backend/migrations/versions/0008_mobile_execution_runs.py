"""Add sandbox execution runs."""

from alembic import op

revision = "0008_mobile_execution_runs"
down_revision = "0007_mobile_bundles_approvals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.execution_run (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            bundle_id uuid NOT NULL,
            approval_id uuid NOT NULL,
            order_id uuid NOT NULL,
            bundle_hash bytea NOT NULL,
            purpose text NOT NULL CHECK (purpose = 'send_message'),
            channel text NOT NULL CHECK (channel = 'email'),
            sandbox_mode boolean NOT NULL DEFAULT true CHECK (sandbox_mode = true),
            status text NOT NULL CHECK (status = 'recorded'),
            recipient text NOT NULL,
            subject text NOT NULL,
            body text NOT NULL,
            receipt jsonb NOT NULL,
            executed_by uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            executed_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (business_id, id),
            UNIQUE (business_id, bundle_id),
            UNIQUE (approval_id),
            UNIQUE (business_id, executed_by, command_key),
            FOREIGN KEY (business_id, bundle_id)
                REFERENCES mobile.action_bundle (business_id, id),
            FOREIGN KEY (approval_id)
                REFERENCES mobile.bundle_approval (id),
            FOREIGN KEY (business_id, order_id)
                REFERENCES mobile.order_draft (business_id, id)
        );
        CREATE INDEX ON mobile.execution_run (business_id, order_id, executed_at DESC);

        ALTER TABLE mobile.execution_run ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_execution_run ON mobile.execution_run
            FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = execution_run.business_id
            )
        );
        CREATE POLICY create_execution_run ON mobile.execution_run
            FOR INSERT TO mobile_runtime WITH CHECK (
            executed_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = execution_run.business_id
                AND role IN ('owner', 'risk_officer')
            )
        );

        GRANT SELECT, INSERT ON mobile.execution_run TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS create_execution_run ON mobile.execution_run;
        DROP POLICY IF EXISTS member_execution_run ON mobile.execution_run;
        DROP TABLE IF EXISTS mobile.execution_run;
    """)
