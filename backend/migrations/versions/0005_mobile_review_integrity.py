"""Enforce review evidence ownership and opening cash freshness."""

from alembic import op

revision = "0005_mobile_review_integrity"
down_revision = "0004_mobile_review_confirm"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.business
            ADD CONSTRAINT opening_cash_minor_api_range
                CHECK (opening_cash_minor <= 999999999999999999);
        ALTER TABLE mobile.reserve_policy
            ADD CONSTRAINT reserve_minor_api_range
                CHECK (min_reserve_minor <= 999999999999999999);
        ALTER TABLE mobile.obligation
            ADD CONSTRAINT obligation_minor_api_range
                CHECK (amount_minor <= 999999999999999999);

        ALTER TABLE mobile.order_draft
            ADD CONSTRAINT order_draft_business_id_id_key UNIQUE (business_id, id);
        ALTER TABLE mobile.input_snapshot
            ADD CONSTRAINT snapshot_order_fk FOREIGN KEY (business_id, order_id)
                REFERENCES mobile.order_draft (business_id, id),
            ADD CONSTRAINT snapshot_order_identity_key UNIQUE (business_id, order_id, id);
        ALTER TABLE mobile.order_draft
            ADD CONSTRAINT order_confirmed_snapshot_fk
                FOREIGN KEY (business_id, id, confirmed_snapshot_id)
                REFERENCES mobile.input_snapshot (business_id, order_id, id);
        ALTER TABLE mobile.audit_log
            ADD CONSTRAINT audit_order_fk FOREIGN KEY (business_id, order_id)
                REFERENCES mobile.order_draft (business_id, id);

        CREATE FUNCTION mobile.revise_opening_cash() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            NEW.financial_revision := OLD.financial_revision + 1;
            UPDATE mobile.order_draft
            SET status = 'draft', confirmed_snapshot_id = NULL
            WHERE business_id = OLD.id AND status = 'confirmed';
            RETURN NEW;
        END;
        $$;

        CREATE TRIGGER opening_cash_revision_bump
            BEFORE UPDATE OF opening_cash_minor, opening_cash_date, opening_cash_source
            ON mobile.business FOR EACH ROW
            WHEN (
                (OLD.opening_cash_minor, OLD.opening_cash_date, OLD.opening_cash_source)
                IS DISTINCT FROM
                (NEW.opening_cash_minor, NEW.opening_cash_date, NEW.opening_cash_source)
            )
            EXECUTE FUNCTION mobile.revise_opening_cash();

        UPDATE mobile.order_draft AS orders
        SET status = 'draft', confirmed_snapshot_id = NULL
        FROM mobile.business AS business, mobile.input_snapshot AS snapshot
        WHERE orders.business_id = business.id
          AND orders.confirmed_snapshot_id = snapshot.id
          AND (
              NULLIF(btrim(business.opening_cash_source), '') IS NULL
              OR snapshot.payload -> 'opening_cash' IS DISTINCT FROM jsonb_build_object(
                  'amount_minor', business.opening_cash_minor::text,
                  'as_of_date', business.opening_cash_date,
                  'currency', business.currency,
                  'source', business.opening_cash_source
              )
          );
    """)


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER opening_cash_revision_bump ON mobile.business;
        DROP FUNCTION mobile.revise_opening_cash();
        ALTER TABLE mobile.audit_log DROP CONSTRAINT audit_order_fk;
        ALTER TABLE mobile.order_draft DROP CONSTRAINT order_confirmed_snapshot_fk;
        ALTER TABLE mobile.input_snapshot
            DROP CONSTRAINT snapshot_order_fk,
            DROP CONSTRAINT snapshot_order_identity_key;
        ALTER TABLE mobile.order_draft DROP CONSTRAINT order_draft_business_id_id_key;
        ALTER TABLE mobile.obligation DROP CONSTRAINT obligation_minor_api_range;
        ALTER TABLE mobile.reserve_policy DROP CONSTRAINT reserve_minor_api_range;
        ALTER TABLE mobile.business DROP CONSTRAINT opening_cash_minor_api_range;
    """)
