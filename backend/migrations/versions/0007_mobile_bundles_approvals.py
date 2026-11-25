"""Add action bundles, password step-up grants, and bundle approvals."""

from alembic import op

revision = "0007_mobile_bundles_approvals"
down_revision = "0006_mobile_evaluations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.action_bundle (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            order_id uuid NOT NULL,
            evaluation_id uuid NOT NULL,
            snapshot_id uuid NOT NULL,
            order_version integer NOT NULL CHECK (order_version >= 1),
            input_version integer NOT NULL CHECK (input_version >= 1),
            financial_revision integer NOT NULL CHECK (financial_revision >= 1),
            option_key text NOT NULL,
            purpose text NOT NULL CHECK (purpose = 'send_message'),
            channel text NOT NULL CHECK (channel = 'email'),
            sandbox_mode boolean NOT NULL DEFAULT true CHECK (sandbox_mode = true),
            recipient text NOT NULL,
            subject text NOT NULL,
            body text NOT NULL,
            manifest jsonb NOT NULL,
            bundle_hash bytea NOT NULL,
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL CHECK (
                expires_at > created_at AND expires_at <= created_at + interval '24 hours'
            ),
            UNIQUE (business_id, id),
            UNIQUE (business_id, created_by, command_key),
            FOREIGN KEY (business_id, order_id, evaluation_id)
                REFERENCES mobile.evaluation (business_id, order_id, id),
            FOREIGN KEY (business_id, order_id, snapshot_id)
                REFERENCES mobile.input_snapshot (business_id, order_id, id)
        );
        CREATE INDEX ON mobile.action_bundle (business_id, order_id, created_at DESC);

        CREATE TABLE mobile.step_up_window (
            scope bytea NOT NULL,
            starts_at timestamptz NOT NULL,
            attempts integer NOT NULL,
            PRIMARY KEY (scope, starts_at)
        );
        CREATE INDEX ON mobile.step_up_window (starts_at);

        CREATE TABLE mobile.step_up_grant (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            user_id uuid NOT NULL REFERENCES mobile.app_user,
            session_token_digest bytea NOT NULL REFERENCES mobile.session (token_digest)
                ON DELETE CASCADE,
            bundle_id uuid NOT NULL,
            purpose text NOT NULL CHECK (purpose = 'send_message'),
            bundle_hash bytea NOT NULL,
            created_at timestamptz NOT NULL,
            expires_at timestamptz NOT NULL CHECK (
                expires_at > created_at AND expires_at <= created_at + interval '5 minutes'
            ),
            consumed_at timestamptz,
            FOREIGN KEY (business_id, bundle_id)
                REFERENCES mobile.action_bundle (business_id, id)
        );
        CREATE INDEX ON mobile.step_up_grant (business_id, bundle_id, user_id);

        CREATE TABLE mobile.bundle_approval (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            bundle_id uuid NOT NULL,
            order_id uuid NOT NULL,
            bundle_hash bytea NOT NULL,
            decision text NOT NULL CHECK (decision = 'approved'),
            step_up_grant_id uuid NOT NULL REFERENCES mobile.step_up_grant (id),
            approved_by uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            approved_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE (business_id, bundle_id),
            UNIQUE (step_up_grant_id),
            UNIQUE (business_id, approved_by, command_key),
            FOREIGN KEY (business_id, bundle_id)
                REFERENCES mobile.action_bundle (business_id, id),
            FOREIGN KEY (business_id, order_id)
                REFERENCES mobile.order_draft (business_id, id)
        );
        CREATE INDEX ON mobile.bundle_approval (business_id, order_id, approved_at DESC);

        ALTER TABLE mobile.action_bundle ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.step_up_grant ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.bundle_approval ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_action_bundle ON mobile.action_bundle
            FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = action_bundle.business_id
            )
        );
        CREATE POLICY create_action_bundle ON mobile.action_bundle
            FOR INSERT TO mobile_runtime WITH CHECK (
            created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = action_bundle.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );

        CREATE POLICY own_step_up_grant ON mobile.step_up_grant
            FOR ALL TO mobile_runtime
            USING (
                user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = step_up_grant.business_id
                    AND role IN ('owner', 'risk_officer')
                )
            )
            WITH CHECK (
                user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = step_up_grant.business_id
                    AND role IN ('owner', 'risk_officer')
                )
            );

        CREATE POLICY member_bundle_approval ON mobile.bundle_approval
            FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = bundle_approval.business_id
            )
        );
        CREATE POLICY create_bundle_approval ON mobile.bundle_approval
            FOR INSERT TO mobile_runtime WITH CHECK (
            approved_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = bundle_approval.business_id
                AND role IN ('owner', 'risk_officer')
            )
        );

        GRANT SELECT, INSERT ON mobile.action_bundle TO mobile_runtime;
        GRANT SELECT, INSERT, UPDATE, DELETE ON mobile.step_up_window TO mobile_runtime;
        GRANT SELECT, INSERT ON mobile.step_up_grant TO mobile_runtime;
        GRANT UPDATE (consumed_at) ON mobile.step_up_grant TO mobile_runtime;
        GRANT SELECT, INSERT ON mobile.bundle_approval TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS create_bundle_approval ON mobile.bundle_approval;
        DROP POLICY IF EXISTS member_bundle_approval ON mobile.bundle_approval;
        DROP POLICY IF EXISTS own_step_up_grant ON mobile.step_up_grant;
        DROP POLICY IF EXISTS create_action_bundle ON mobile.action_bundle;
        DROP POLICY IF EXISTS member_action_bundle ON mobile.action_bundle;

        DROP TABLE IF EXISTS mobile.bundle_approval;
        DROP TABLE IF EXISTS mobile.step_up_grant;
        DROP TABLE IF EXISTS mobile.step_up_window;
        DROP TABLE IF EXISTS mobile.action_bundle;
    """)
