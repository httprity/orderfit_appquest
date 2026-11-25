"""Allow mobile_runtime to create accounts and initial owner memberships on signup."""

from alembic import op

revision = "0010_mobile_signup"
down_revision = "0009_mobile_execution_approval"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        GRANT INSERT ON mobile.app_user TO mobile_runtime;
        GRANT SELECT, INSERT ON mobile.business TO mobile_runtime;
        GRANT INSERT ON mobile.membership TO mobile_runtime;

        CREATE POLICY create_owner_membership ON mobile.membership
            FOR INSERT TO mobile_runtime
            WITH CHECK (
                user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
                AND role = 'owner'
                AND NOT EXISTS (
                    SELECT 1 FROM mobile.membership AS existing
                    WHERE existing.business_id = membership.business_id
                )
            );
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS create_owner_membership ON mobile.membership;
        REVOKE INSERT ON mobile.membership FROM mobile_runtime;
        REVOKE SELECT, INSERT ON mobile.business FROM mobile_runtime;
        REVOKE INSERT ON mobile.app_user FROM mobile_runtime;
    """)
