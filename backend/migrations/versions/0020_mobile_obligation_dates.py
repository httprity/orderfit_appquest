"""Record immutable revisions to obligation forecast dates."""

from alembic import op

revision = "0020_mobile_obligation_dates"
down_revision = "0019_mobile_opening_balance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.obligation_date_revision (
            business_id uuid NOT NULL,
            obligation_id uuid NOT NULL,
            revision integer NOT NULL CHECK (revision > 0),
            expected_date date NOT NULL,
            reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 240),
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            PRIMARY KEY (business_id, obligation_id, revision),
            UNIQUE (business_id, created_by, command_key),
            FOREIGN KEY (business_id, obligation_id)
                REFERENCES mobile.obligation (business_id, id)
        );
        ALTER TABLE mobile.obligation_date_revision ENABLE ROW LEVEL SECURITY;
        CREATE POLICY member_read ON mobile.obligation_date_revision
            FOR SELECT TO mobile_runtime USING (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = obligation_date_revision.business_id
                )
            );
        CREATE POLICY cash_manager_insert ON mobile.obligation_date_revision
            FOR INSERT TO mobile_runtime WITH CHECK (
                business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND EXISTS (
                    SELECT FROM mobile.membership AS m
                    WHERE m.business_id = obligation_date_revision.business_id
                      AND m.role IN ('owner', 'risk_officer')
                )
            );
        GRANT SELECT, INSERT ON mobile.obligation_date_revision TO mobile_runtime;
        CREATE TRIGGER obligation_date_revision_bump
            AFTER INSERT ON mobile.obligation_date_revision
            FOR EACH ROW EXECUTE FUNCTION mobile.bump_financial_revision();
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.obligation_date_revision) THEN
                RAISE EXCEPTION 'Cannot downgrade with recorded obligation date revisions';
            END IF;
        END;
        $$;
        DROP TABLE mobile.obligation_date_revision;
    """)
