"""Persist the business policy for advances and reserve headroom."""

from alembic import op

revision = "0033_mobile_business_policy"
down_revision = "0032_mobile_explicit_terms"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.business
            ADD COLUMN max_advance_bps integer CHECK (max_advance_bps BETWEEN 0 AND 10000),
            ADD COLUMN reserve_buffer_minor bigint
                CHECK (reserve_buffer_minor BETWEEN 0 AND 9000000000000000);
        GRANT UPDATE (max_advance_bps, reserve_buffer_minor)
            ON mobile.business TO mobile_runtime;
        CREATE TRIGGER business_policy_revision_bump
            BEFORE UPDATE OF max_advance_bps, reserve_buffer_minor ON mobile.business
            FOR EACH ROW
            WHEN ((OLD.max_advance_bps, OLD.reserve_buffer_minor)
                  IS DISTINCT FROM (NEW.max_advance_bps, NEW.reserve_buffer_minor))
            EXECUTE FUNCTION mobile.revise_opening_cash();
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.business WHERE max_advance_bps IS NOT NULL
                       OR reserve_buffer_minor IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot downgrade with configured business policy';
            END IF;
        END
        $$;
        DROP TRIGGER business_policy_revision_bump ON mobile.business;
        ALTER TABLE mobile.business DROP COLUMN max_advance_bps, DROP COLUMN reserve_buffer_minor;
    """)
