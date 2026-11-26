"""Add shared cash postings and obligation settlements."""

from alembic import op

revision = "0015_mobile_settlements"
down_revision = "0014_mobile_order_acceptance"
branch_labels = None
depends_on = None

MEMBER = """
    business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
    AND EXISTS (
        SELECT FROM mobile.membership AS m
        WHERE m.business_id = {table}.business_id {roles}
    )
"""
APPROVER = "AND m.role IN ('owner', 'risk_officer')"


def upgrade() -> None:
    op.execute(f"""
        ALTER TABLE mobile.obligation
            ADD CONSTRAINT obligation_business_id_id_key UNIQUE (business_id, id);

        CREATE TABLE mobile.cash_posting (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            kind text NOT NULL CHECK (
                kind IN ('settlement', 'unallocated', 'cash_entry', 'cheque_clearance')
            ),
            direction text NOT NULL CHECK (direction IN ('in', 'out')),
            amount_minor bigint NOT NULL CHECK (amount_minor > 0),
            effective_date date NOT NULL,
            reference text,
            note text,
            corrects_posting_id uuid,
            correction_reason text,
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            created_at timestamptz NOT NULL DEFAULT now(),
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            UNIQUE (business_id, id),
            UNIQUE (business_id, created_by, command_key),
            FOREIGN KEY (business_id, corrects_posting_id)
                REFERENCES mobile.cash_posting (business_id, id),
            CHECK (
                (corrects_posting_id IS NULL AND correction_reason IS NULL)
                OR (corrects_posting_id IS NOT NULL AND length(btrim(correction_reason)) > 0)
            )
        );
        CREATE INDEX ON mobile.cash_posting (business_id, effective_date, id);
        CREATE INDEX ON mobile.cash_posting (business_id, corrects_posting_id)
            WHERE corrects_posting_id IS NOT NULL;

        CREATE TRIGGER cash_posting_revision_bump
            AFTER INSERT OR UPDATE OR DELETE ON mobile.cash_posting
            FOR EACH ROW EXECUTE FUNCTION mobile.bump_financial_revision();

        CREATE TABLE mobile.settlement (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business ON DELETE CASCADE,
            obligation_id uuid NOT NULL,
            cash_posting_id uuid NOT NULL,
            delta_minor bigint NOT NULL CHECK (delta_minor <> 0),
            effective_date date NOT NULL,
            corrects_settlement_id uuid,
            reason text,
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            created_at timestamptz NOT NULL DEFAULT now(),
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            UNIQUE (business_id, id),
            UNIQUE (business_id, cash_posting_id),
            UNIQUE (business_id, created_by, command_key),
            FOREIGN KEY (business_id, obligation_id)
                REFERENCES mobile.obligation (business_id, id),
            FOREIGN KEY (business_id, cash_posting_id)
                REFERENCES mobile.cash_posting (business_id, id),
            FOREIGN KEY (business_id, corrects_settlement_id)
                REFERENCES mobile.settlement (business_id, id),
            CHECK (
                (corrects_settlement_id IS NULL AND reason IS NULL)
                OR (corrects_settlement_id IS NOT NULL AND length(btrim(reason)) > 0)
            )
        );
        CREATE INDEX ON mobile.settlement (business_id, obligation_id, effective_date, id);

        ALTER TABLE mobile.cash_posting ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.settlement ENABLE ROW LEVEL SECURITY;

        CREATE POLICY member_cash_posting ON mobile.cash_posting
            FOR SELECT TO mobile_runtime
            USING ({MEMBER.format(table="cash_posting", roles="")});
        CREATE POLICY create_cash_posting ON mobile.cash_posting
            FOR INSERT TO mobile_runtime WITH CHECK (
                created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND ({MEMBER.format(table="cash_posting", roles=APPROVER)})
            );

        CREATE POLICY member_settlement ON mobile.settlement
            FOR SELECT TO mobile_runtime
            USING ({MEMBER.format(table="settlement", roles="")});
        CREATE POLICY create_settlement ON mobile.settlement
            FOR INSERT TO mobile_runtime WITH CHECK (
                created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND ({MEMBER.format(table="settlement", roles=APPROVER)})
            );

        GRANT SELECT, INSERT ON mobile.cash_posting, mobile.settlement TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.settlement)
               OR EXISTS (SELECT FROM mobile.cash_posting) THEN
                RAISE EXCEPTION 'Cannot downgrade with recorded settlements or cash postings';
            END IF;
        END;
        $$;
        REVOKE SELECT, INSERT ON mobile.cash_posting, mobile.settlement FROM mobile_runtime;
        DROP POLICY create_settlement ON mobile.settlement;
        DROP POLICY member_settlement ON mobile.settlement;
        DROP POLICY create_cash_posting ON mobile.cash_posting;
        DROP POLICY member_cash_posting ON mobile.cash_posting;
        DROP TABLE mobile.settlement;
        DROP TRIGGER cash_posting_revision_bump ON mobile.cash_posting;
        DROP TABLE mobile.cash_posting;
        ALTER TABLE mobile.obligation DROP CONSTRAINT obligation_business_id_id_key;
    """)
