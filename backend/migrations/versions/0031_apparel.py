from alembic import op

revision = "0031_apparel"
down_revision = "0030_mobile_decision_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.business ADD COLUMN sector text NOT NULL DEFAULT 'apparel';
        CREATE FUNCTION mobile.update_business_sector() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            IF current_user = 'mobile_runtime' AND NOT EXISTS (
                SELECT FROM mobile.membership WHERE business_id = OLD.id AND role = 'owner'
                AND user_id = nullif(current_setting('mobile.user_id', true), '')::uuid
            ) THEN
                RAISE EXCEPTION 'Only the business owner can change sector' USING ERRCODE = '42501';
            END IF;
            IF OLD.sector IS DISTINCT FROM NEW.sector THEN
                NEW.financial_revision := OLD.financial_revision + 1;
                UPDATE mobile.order_draft SET status = 'draft', confirmed_snapshot_id = NULL,
                    live_evaluation_id = NULL WHERE business_id = OLD.id AND status = 'confirmed';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER sector_owner_check BEFORE UPDATE OF sector ON mobile.business
            FOR EACH ROW EXECUTE FUNCTION mobile.update_business_sector();
        GRANT UPDATE (sector) ON mobile.business TO mobile_runtime;
        ALTER TABLE mobile.order_draft ADD COLUMN costing jsonb;
        GRANT UPDATE (costing) ON mobile.order_draft TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE mobile.order_draft DROP COLUMN costing")
    op.execute("DROP TRIGGER sector_owner_check ON mobile.business")
    op.execute("DROP FUNCTION mobile.update_business_sector()")
    op.execute("ALTER TABLE mobile.business DROP COLUMN sector")
