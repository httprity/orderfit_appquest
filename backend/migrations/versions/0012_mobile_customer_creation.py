"""Allow authorized mobile users to create customers."""

from alembic import op

revision = "0012_mobile_customer_creation"
down_revision = "0011_signup_business_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.customer
            ADD COLUMN created_by uuid REFERENCES mobile.app_user,
            ADD COLUMN command_key uuid,
            ADD CONSTRAINT customer_creation_command UNIQUE (business_id, created_by, command_key),
            ADD CHECK ((created_by IS NULL) = (command_key IS NULL));

        GRANT INSERT (id, business_id, name, created_by, command_key)
            ON mobile.customer TO mobile_runtime;
        CREATE POLICY create_customers ON mobile.customer FOR INSERT TO mobile_runtime WITH CHECK (
            created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND command_key IS NOT NULL
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = customer.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );
    """)


def downgrade() -> None:
    op.execute("""
        DROP POLICY create_customers ON mobile.customer;
        REVOKE INSERT (id, business_id, name, created_by, command_key)
            ON mobile.customer FROM mobile_runtime;
        ALTER TABLE mobile.customer DROP COLUMN created_by, DROP COLUMN command_key;
    """)
