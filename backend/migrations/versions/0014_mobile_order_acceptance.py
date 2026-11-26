"""Persist accepted orders and their scheduled baseline cash flows."""

from alembic import op

revision = "0014_mobile_order_acceptance"
down_revision = "0013_mobile_cash_settings"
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
        ALTER TABLE mobile.order_draft DROP CONSTRAINT order_draft_status_check;
        ALTER TABLE mobile.order_draft ADD CONSTRAINT order_draft_status_check
            CHECK (status IN ('draft', 'confirmed', 'accepted'));

        CREATE TABLE mobile.order_acceptance (
            order_id uuid PRIMARY KEY,
            business_id uuid NOT NULL,
            evaluation_id uuid NOT NULL,
            accepted_by uuid NOT NULL REFERENCES mobile.app_user,
            accepted_at timestamptz NOT NULL DEFAULT now(),
            command_key uuid NOT NULL,
            UNIQUE (business_id, accepted_by, command_key),
            UNIQUE (business_id, order_id),
            FOREIGN KEY (business_id, order_id, evaluation_id)
                REFERENCES mobile.evaluation (business_id, order_id, id)
        );
        ALTER TABLE mobile.order_acceptance ENABLE ROW LEVEL SECURITY;
        CREATE POLICY member_order_acceptance ON mobile.order_acceptance
            FOR SELECT TO mobile_runtime
            USING ({MEMBER.format(table="order_acceptance", roles="")});
        CREATE POLICY create_order_acceptance ON mobile.order_acceptance
            FOR INSERT TO mobile_runtime WITH CHECK (
                accepted_by = nullif(current_setting('mobile.user_id', true), '')::uuid
                AND ({MEMBER.format(table="order_acceptance", roles=APPROVER)})
            );
        GRANT SELECT, INSERT ON mobile.order_acceptance TO mobile_runtime;

        ALTER TABLE mobile.obligation
            ADD COLUMN accepted_order_id uuid,
            ADD CONSTRAINT obligation_accepted_order_fk FOREIGN KEY (business_id, accepted_order_id)
                REFERENCES mobile.order_acceptance (business_id, order_id),
            ADD CONSTRAINT obligation_accepted_order_direction_key
                UNIQUE (accepted_order_id, direction);
        CREATE POLICY create_accepted_order_obligation ON mobile.obligation
            FOR INSERT TO mobile_runtime WITH CHECK (
                accepted_order_id IS NOT NULL
                AND voided_at IS NULL
                AND ({MEMBER.format(table="obligation", roles=APPROVER)})
            );
        GRANT INSERT (id, business_id, direction, amount_minor, event_date,
                      description, source, accepted_order_id)
            ON mobile.obligation TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM mobile.order_acceptance) THEN
                RAISE EXCEPTION 'Cannot downgrade with recorded order acceptances';
            END IF;
        END;
        $$;
        REVOKE INSERT (id, business_id, direction, amount_minor, event_date,
                       description, source, accepted_order_id)
            ON mobile.obligation FROM mobile_runtime;
        DROP POLICY create_accepted_order_obligation ON mobile.obligation;
        ALTER TABLE mobile.obligation DROP COLUMN accepted_order_id;
        DROP TABLE mobile.order_acceptance;
        ALTER TABLE mobile.order_draft DROP CONSTRAINT order_draft_status_check;
        ALTER TABLE mobile.order_draft ADD CONSTRAINT order_draft_status_check
            CHECK (status IN ('draft', 'confirmed'));
    """)
