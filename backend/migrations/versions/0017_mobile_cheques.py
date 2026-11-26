"""Persist cheque identity and append-only evidence."""

from alembic import op

revision = "0017_mobile_cheques"
down_revision = "0016_mobile_settlements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.cheque (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            obligation_id uuid NOT NULL,
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            reference text NOT NULL CHECK (length(btrim(reference)) > 0),
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            UNIQUE (business_id, id),
            FOREIGN KEY (business_id, obligation_id) REFERENCES mobile.obligation (business_id, id)
        );
        CREATE INDEX ON mobile.cheque (business_id, obligation_id);
        CREATE UNIQUE INDEX cheque_reference_per_receivable
            ON mobile.cheque (business_id, obligation_id, reference);

        CREATE TABLE mobile.cheque_transition (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL,
            cheque_id uuid NOT NULL,
            status text NOT NULL CHECK (
                status IN ('received', 'deposited', 'cleared', 'dishonoured')
            ),
            effective_date date NOT NULL,
            reference text,
            cash_posting_id uuid,
            fee_posting_id uuid,
            allocated_minor bigint NOT NULL DEFAULT 0 CHECK (allocated_minor >= 0),
            reconciliation_minor bigint NOT NULL DEFAULT 0 CHECK (reconciliation_minor >= 0),
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            created_at timestamptz NOT NULL DEFAULT now(),
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            UNIQUE (business_id, cheque_id, status),
            UNIQUE (business_id, created_by, command_key),
            FOREIGN KEY (business_id, cheque_id) REFERENCES mobile.cheque (business_id, id),
            FOREIGN KEY (business_id, cash_posting_id)
                REFERENCES mobile.cash_posting (business_id, id),
            FOREIGN KEY (business_id, fee_posting_id)
                REFERENCES mobile.cash_posting (business_id, id)
        );
    """)
    op.execute("""
        CREATE TRIGGER cheque_forecast_revision_bump
            AFTER INSERT ON mobile.cheque_transition
            FOR EACH ROW WHEN (NEW.status = 'received' OR (
                NEW.status = 'dishonoured' AND NEW.cash_posting_id IS NULL
                AND NEW.fee_posting_id IS NULL
            ))
            EXECUTE FUNCTION mobile.bump_financial_revision();
    """)
    op.execute("""
        ALTER TABLE mobile.cash_posting DROP CONSTRAINT cash_posting_kind_check;
        ALTER TABLE mobile.cash_posting ADD CONSTRAINT cash_posting_kind_check CHECK (
            kind IN ('settlement', 'unallocated', 'cash_entry', 'cheque_clearance',
                     'cheque_return', 'cheque_fee')
        );
        ALTER TABLE mobile.cash_posting ADD COLUMN replacement_cheque_id uuid;
        ALTER TABLE mobile.cash_posting ADD CONSTRAINT cash_posting_replacement_cheque_fk
            FOREIGN KEY (business_id, replacement_cheque_id)
            REFERENCES mobile.cheque (business_id, id);
    """)
    for table in ("cheque", "cheque_transition"):
        member = f"""
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership AS m
                WHERE m.business_id = {table}.business_id {{roles}}
            )
        """
        op.execute(f"""
            ALTER TABLE mobile.{table} ENABLE ROW LEVEL SECURITY;
            CREATE POLICY member_read ON mobile.{table} FOR SELECT TO mobile_runtime
                USING ({member.format(roles="")});
            CREATE POLICY cash_manager_insert ON mobile.{table} FOR INSERT TO mobile_runtime
                WITH CHECK (
                    created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                    AND ({member.format(roles="AND m.role IN ('owner', 'risk_officer')")})
                );
            GRANT SELECT, INSERT ON mobile.{table} TO mobile_runtime;
        """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.cheque) THEN
                RAISE EXCEPTION 'Cannot downgrade with recorded cheques';
            END IF;
        END;
        $$;
        ALTER TABLE mobile.cash_posting DROP COLUMN replacement_cheque_id;
        ALTER TABLE mobile.cash_posting DROP CONSTRAINT cash_posting_kind_check;
        ALTER TABLE mobile.cash_posting ADD CONSTRAINT cash_posting_kind_check CHECK (
            kind IN ('settlement', 'unallocated', 'cash_entry', 'cheque_clearance')
        );
        DROP TABLE mobile.cheque_transition;
        DROP TABLE mobile.cheque;
    """)
