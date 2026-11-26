"""Create provisioned mobile identity and the order draft boundary."""

from alembic import op

revision = "0002_mobile_identity_orders"
down_revision = "0001_mobile_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE mobile.app_user (
            id uuid PRIMARY KEY,
            email text UNIQUE NOT NULL CHECK (email = lower(email)),
            password_hash text NOT NULL
        );
        CREATE TABLE mobile.business (
            id uuid PRIMARY KEY,
            name text NOT NULL
        );
        CREATE TABLE mobile.membership (
            user_id uuid REFERENCES mobile.app_user ON DELETE CASCADE,
            business_id uuid REFERENCES mobile.business ON DELETE CASCADE,
            role text NOT NULL CHECK (
                role IN ('owner', 'risk_officer', 'commercial_lead', 'auditor', 'viewer')
            ),
            PRIMARY KEY (user_id, business_id)
        );
        CREATE TABLE mobile.session (
            token_digest bytea PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES mobile.app_user ON DELETE CASCADE,
            expires_at timestamptz NOT NULL,
            last_seen_at timestamptz NOT NULL
        );
        CREATE TABLE mobile.signin_window (
            scope bytea NOT NULL,
            starts_at timestamptz NOT NULL,
            attempts integer NOT NULL,
            PRIMARY KEY (scope, starts_at)
        );
        CREATE INDEX ON mobile.signin_window (starts_at);
        CREATE TABLE mobile.customer (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            name text NOT NULL,
            UNIQUE (business_id, id)
        );
        CREATE TABLE mobile.order_draft (
            id uuid PRIMARY KEY,
            business_id uuid NOT NULL REFERENCES mobile.business,
            created_by uuid NOT NULL REFERENCES mobile.app_user,
            command_key uuid NOT NULL,
            request_digest bytea NOT NULL,
            customer_id uuid NOT NULL,
            public_ref text NOT NULL,
            order_date date NOT NULL,
            delivery_date date NOT NULL CHECK (delivery_date >= order_date),
            payment_days integer NOT NULL CHECK (payment_days BETWEEN 0 AND 999),
            order_value_minor bigint NOT NULL CHECK (order_value_minor > 0),
            cost_date date CHECK (cost_date >= order_date),
            cost_minor bigint CHECK (cost_minor > 0),
            CHECK ((cost_minor IS NULL) = (cost_date IS NULL)),
            UNIQUE (business_id, created_by, command_key),
            FOREIGN KEY (business_id, customer_id) REFERENCES mobile.customer (business_id, id)
        );

        ALTER TABLE mobile.membership ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.customer ENABLE ROW LEVEL SECURITY;
        ALTER TABLE mobile.order_draft ENABLE ROW LEVEL SECURITY;
        CREATE POLICY own_memberships ON mobile.membership FOR SELECT TO mobile_runtime
            USING (user_id = nullif(current_setting('mobile.user_id', true), '')::uuid);
        CREATE POLICY member_customers ON mobile.customer FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = customer.business_id
            )
        );
        CREATE POLICY member_orders ON mobile.order_draft FOR SELECT TO mobile_runtime USING (
            business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = order_draft.business_id
            )
        );
        CREATE POLICY create_orders ON mobile.order_draft FOR INSERT TO mobile_runtime WITH CHECK (
            created_by = nullif(current_setting('mobile.user_id', true), '')::uuid
            AND business_id = nullif(current_setting('mobile.business_id', true), '')::uuid
            AND EXISTS (
                SELECT FROM mobile.membership WHERE membership.business_id = order_draft.business_id
                AND role IN ('owner', 'risk_officer', 'commercial_lead')
            )
        );
        GRANT USAGE ON SCHEMA mobile TO mobile_runtime;
        GRANT SELECT ON mobile.app_user, mobile.membership, mobile.customer TO mobile_runtime;
        GRANT SELECT, INSERT ON mobile.order_draft TO mobile_runtime;
        GRANT SELECT, INSERT, DELETE ON mobile.session TO mobile_runtime;
        GRANT UPDATE (last_seen_at) ON mobile.session TO mobile_runtime;
        GRANT SELECT, INSERT, UPDATE, DELETE ON mobile.signin_window TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE mobile.order_draft, mobile.customer, mobile.signin_window,
            mobile.session, mobile.membership, mobile.business, mobile.app_user;
        REVOKE USAGE ON SCHEMA mobile FROM mobile_runtime;
    """)
