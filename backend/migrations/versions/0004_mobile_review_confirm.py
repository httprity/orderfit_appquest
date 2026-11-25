"""Add financial inputs, review snapshots, and audit evidence."""

from alembic import op

revision = "0004_mobile_review_confirm"
down_revision = "0003_mobile_order_list"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.business
            ADD COLUMN financial_revision integer NOT NULL DEFAULT 1
                CHECK (financial_revision >= 1),
            ADD COLUMN currency text NOT NULL DEFAULT 'BDT' CHECK (currency = 'BDT'),
            ADD COLUMN opening_cash_minor bigint CHECK (opening_cash_minor >= 0),
            ADD COLUMN opening_cash_date date,
            ADD COLUMN opening_cash_source text;

        CREATE TABLE mobile.reserve_policy (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            revision integer NOT NULL DEFAULT 1 CHECK (revision >= 1),
            min_reserve_minor bigint NOT NULL CHECK (min_reserve_minor >= 0),
            effective_date date NOT NULL,
            source text NOT NULL,
            is_active boolean NOT NULL DEFAULT true,
            UNIQUE (business_id, id)
        );
        CREATE INDEX ON mobile.reserve_policy (business_id, is_active, effective_date DESC);

        CREATE TABLE mobile.obligation (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            revision integer NOT NULL DEFAULT 1 CHECK (revision >= 1),
            direction text NOT NULL CHECK (direction IN ('in', 'out')),
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            event_date date NOT NULL,
            description text NOT NULL,
            source text NOT NULL,
            voided_at timestamptz
        );
        CREATE INDEX ON mobile.obligation (business_id, event_date, id);

        ALTER TABLE mobile.order_draft
            ADD COLUMN version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
            ADD COLUMN input_version integer NOT NULL DEFAULT 1 CHECK (input_version >= 1),
            ADD COLUMN status text NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'confirmed')),
            ADD COLUMN confirmed_snapshot_id uuid;

        CREATE TABLE mobile.input_snapshot (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            order_id uuid NOT NULL REFERENCES mobile.order_draft,
            order_version integer NOT NULL CHECK (order_version >= 1),
            input_version integer NOT NULL CHECK (input_version >= 1),
            financial_revision integer NOT NULL CHECK (financial_revision >= 1),
            snapshot_hash bytea NOT NULL,
            payload jsonb NOT NULL,
            canonical_payload bytea NOT NULL,
            acknowledged_warning_codes jsonb NOT NULL DEFAULT '[]'::jsonb,
            confirmed_by uuid NOT NULL REFERENCES mobile.app_user,
            confirmed_at timestamptz NOT NULL,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            UNIQUE (business_id, confirmed_by, command_key),
            UNIQUE (business_id, id)
        );
        CREATE INDEX ON mobile.input_snapshot (business_id, order_id, confirmed_at DESC);

        ALTER TABLE mobile.order_draft
            ADD FOREIGN KEY (business_id, confirmed_snapshot_id)
            REFERENCES mobile.input_snapshot (business_id, id);

        CREATE TABLE mobile.audit_log (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            actor_id uuid NOT NULL REFERENCES mobile.app_user,
            action text NOT NULL,
            order_id uuid REFERENCES mobile.order_draft,
            payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ON mobile.audit_log (business_id, order_id, created_at DESC);

        CREATE FUNCTION mobile.bump_financial_revision() RETURNS trigger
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

        CREATE TRIGGER reserve_policy_revision_bump
            AFTER INSERT OR UPDATE OR DELETE ON mobile.reserve_policy
            FOR EACH ROW EXECUTE FUNCTION mobile.bump_financial_revision();

        CREATE TRIGGER obligation_revision_bump
            AFTER INSERT OR UPDATE OR DELETE ON mobile.obligation
            FOR EACH ROW EXECUTE FUNCTION mobile.bump_financial_revision();

        ALTER TABLE mobile.business ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.reserve_policy ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.obligation ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.input_snapshot ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.audit_log ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_business ON mobile.business FOR SELECT TO mobile_runtime USING (
            id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = business.id
            )
        );
        CREATE POLICY lock_business ON mobile.business FOR UPDATE TO mobile_runtime USING (
            id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = business.id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        ) WITH CHECK (false);
        CREATE POLICY member_reserve_policy ON mobile.reserve_policy
            FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = reserve_policy.business_id
            )
        );
        CREATE POLICY member_obligation ON mobile.obligation FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = obligation.business_id
            )
        );
        CREATE POLICY member_input_snapshot ON mobile.input_snapshot
            FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = input_snapshot.business_id
            )
        );
        CREATE POLICY create_input_snapshot ON mobile.input_snapshot
            FOR INSERT TO mobile_runtime WITH CHECK (
            confirmed_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership
                WHERE membership.business_id = input_snapshot.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );
        CREATE POLICY member_audit_log ON mobile.audit_log FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = audit_log.business_id
            )
        );
        CREATE POLICY create_audit_log ON mobile.audit_log FOR INSERT TO mobile_runtime WITH CHECK (
            actor_id = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = audit_log.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );
        CREATE POLICY update_orders ON mobile.order_draft FOR UPDATE TO mobile_runtime
            USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = order_draft.business_id
                    AND role IN ('owner', 'risk_officer', 'commercial_lead')
                )
            )
            WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership
                    WHERE membership.business_id = order_draft.business_id
                    AND role IN ('owner', 'risk_officer', 'commercial_lead')
                )
            );

        GRANT SELECT ON mobile.business, mobile.reserve_policy, mobile.obligation
            TO mobile_runtime;
        GRANT UPDATE (financial_revision) ON mobile.business TO mobile_runtime;
        GRANT UPDATE (status, confirmed_snapshot_id, version, input_version)
            ON mobile.order_draft TO mobile_runtime;
        GRANT SELECT, INSERT ON mobile.input_snapshot, mobile.audit_log TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS update_orders ON mobile.order_draft;
        DROP TABLE IF EXISTS mobile.audit_log;
        ALTER TABLE mobile.order_draft
            DROP COLUMN IF EXISTS confirmed_snapshot_id,
            DROP COLUMN IF EXISTS status,
            DROP COLUMN IF EXISTS input_version,
            DROP COLUMN IF EXISTS version;
        DROP TABLE IF EXISTS mobile.input_snapshot;
        DROP TRIGGER IF EXISTS obligation_revision_bump ON mobile.obligation;
        DROP TRIGGER IF EXISTS reserve_policy_revision_bump ON mobile.reserve_policy;
        DROP FUNCTION IF EXISTS mobile.bump_financial_revision();
        DROP TABLE IF EXISTS mobile.obligation, mobile.reserve_policy;
        DROP POLICY IF EXISTS lock_business ON mobile.business;
        DROP POLICY IF EXISTS member_business ON mobile.business;
        REVOKE SELECT, UPDATE (financial_revision) ON mobile.business FROM mobile_runtime;
        ALTER TABLE mobile.business DISABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.business
            DROP COLUMN IF EXISTS opening_cash_source,
            DROP COLUMN IF EXISTS opening_cash_date,
            DROP COLUMN IF EXISTS opening_cash_minor,
            DROP COLUMN IF EXISTS currency,
            DROP COLUMN IF EXISTS financial_revision;
    """)
