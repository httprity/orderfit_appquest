"""Preserve opening cash versions and reviewed posting dispositions."""

from alembic import op

revision = "0019_mobile_opening_balance"
down_revision = "0018_mobile_cash_entries"
branch_labels = None
depends_on = None

SCOPE = """
    business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
    AND EXISTS (
        SELECT FROM mobile.membership AS m
        WHERE m.business_id = opening_cash_version.business_id {role}
    )
"""


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE mobile.opening_cash_version (
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            version integer NOT NULL CHECK (version > 0),
            amount_minor bigint NOT NULL CHECK (amount_minor >= 0),
            cutoff date NOT NULL,
            source text NOT NULL CHECK (length(btrim(source)) BETWEEN 1 AND 240),
            dispositions jsonb NOT NULL CHECK (jsonb_typeof(dispositions) = 'object'),
            recorded_by uuid NOT NULL REFERENCES mobile.app_user,
            recorded_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (business_id, version)
        );
        ALTER TABLE mobile.opening_cash_version ENABLE ROW LEVEL SECURITY;
        CREATE POLICY read_opening_cash_version ON mobile.opening_cash_version
            FOR SELECT TO mobile_runtime USING ({SCOPE.format(role="")});
        CREATE POLICY add_opening_cash_version ON mobile.opening_cash_version
            FOR INSERT TO mobile_runtime WITH CHECK (
                {SCOPE.format(role="AND m.role IN ('owner', 'risk_officer')")}
                AND recorded_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            );
        GRANT SELECT, INSERT (business_id, version, amount_minor, cutoff, source,
                              dispositions, recorded_by)
            ON mobile.opening_cash_version TO mobile_runtime;
        CREATE FUNCTION mobile.revise_opening_dispositions() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            -- A changed reported balance already invalidates through mobile.business.
            UPDATE mobile.business
            SET financial_revision = financial_revision + 1
            WHERE id = NEW.business_id
              AND (opening_cash_minor, opening_cash_date, opening_cash_source)
                  = (NEW.amount_minor, NEW.cutoff, NEW.source);
            IF FOUND THEN
                UPDATE mobile.order_draft
                SET status = 'draft', confirmed_snapshot_id = NULL, live_evaluation_id = NULL
                WHERE business_id = NEW.business_id
                  AND status <> 'accepted'
                  AND (status = 'confirmed' OR live_evaluation_id IS NOT NULL);
            END IF;
            RETURN NULL;
        END;
        $$;
        CREATE TRIGGER opening_cash_version_revision_bump
            AFTER INSERT ON mobile.opening_cash_version FOR EACH ROW
            EXECUTE FUNCTION mobile.revise_opening_dispositions();
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.opening_cash_version) THEN
                RAISE EXCEPTION 'Cannot downgrade with opening cash reconciliation history';
            END IF;
        END;
        $$;
        DROP TABLE mobile.opening_cash_version;
        DROP FUNCTION mobile.revise_opening_dispositions();
    """)
