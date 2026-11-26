"""Allow authorized business members to maintain cash settings."""

from alembic import op

revision = "0013_mobile_cash_settings"
down_revision = "0012_mobile_customer_creation"
branch_labels = None
depends_on = None

BUSINESS_SCOPE = """
    id = nullif(current_setting('mobile.business_id', true), '')::uuid
    AND EXISTS (
        SELECT FROM mobile.membership WHERE membership.business_id = business.id
        AND role IN ('owner', 'risk_officer')
    )
"""
RESERVE_SCOPE = """
    business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
    AND EXISTS (
        SELECT FROM mobile.membership WHERE membership.business_id = reserve_policy.business_id
        AND role IN ('owner', 'risk_officer')
    )
"""


def upgrade() -> None:
    op.execute(f"""
        REVOKE UPDATE (financial_revision) ON mobile.business FROM mobile_runtime;
        GRANT UPDATE (opening_cash_minor, opening_cash_date, opening_cash_source)
            ON mobile.business TO mobile_runtime;
        CREATE POLICY edit_business_cash ON mobile.business FOR UPDATE TO mobile_runtime
            USING ({BUSINESS_SCOPE}) WITH CHECK ({BUSINESS_SCOPE});

        GRANT UPDATE (is_active), INSERT (id, business_id, revision, min_reserve_minor,
            effective_date, source) ON mobile.reserve_policy TO mobile_runtime;
        CREATE POLICY retire_cash_reserve ON mobile.reserve_policy FOR UPDATE TO mobile_runtime
            USING (is_active AND ({RESERVE_SCOPE}))
            WITH CHECK (NOT is_active AND ({RESERVE_SCOPE}));
        CREATE POLICY add_cash_reserve ON mobile.reserve_policy FOR INSERT TO mobile_runtime
            WITH CHECK (is_active AND ({RESERVE_SCOPE}));
    """)


def downgrade() -> None:
    op.execute("""
        GRANT UPDATE (financial_revision) ON mobile.business TO mobile_runtime;
        DROP POLICY add_cash_reserve ON mobile.reserve_policy;
        DROP POLICY retire_cash_reserve ON mobile.reserve_policy;
        DROP POLICY edit_business_cash ON mobile.business;
        REVOKE UPDATE (is_active), INSERT (id, business_id, revision, min_reserve_minor,
            effective_date, source) ON mobile.reserve_policy FROM mobile_runtime;
        REVOKE UPDATE (opening_cash_minor, opening_cash_date, opening_cash_source)
            ON mobile.business FROM mobile_runtime;
    """)
