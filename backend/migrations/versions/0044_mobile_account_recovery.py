"""Add verified account email and the bounded mobile recovery outbox."""

from alembic import op

revision = "0044_mobile_account_recovery"
down_revision = "0043_mobile_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.app_user ADD COLUMN email_verified_at timestamptz;
        ALTER TABLE mobile.session ADD COLUMN issued_at timestamptz;
        ALTER TABLE mobile.session ALTER COLUMN issued_at SET DEFAULT clock_timestamp();
        CREATE INDEX session_by_user ON mobile.session (user_id);
        CREATE INDEX step_up_grant_by_session ON mobile.step_up_grant (session_token_digest);
        GRANT UPDATE (password_hash, email_verified_at) ON mobile.app_user TO mobile_runtime;

        CREATE TABLE mobile.account_mail (
            id uuid PRIMARY KEY,
            kind text NOT NULL CHECK (kind IN ('verify', 'reset', 'password_changed')),
            recipient text NOT NULL,
            recipient_key bytea NOT NULL CHECK (octet_length(recipient_key) = 32),
            lang text NOT NULL CHECK (lang IN ('en', 'bn')),
            command_key uuid NOT NULL,
            user_id uuid REFERENCES mobile.app_user ON DELETE CASCADE,
            token_digest bytea UNIQUE CHECK (octet_length(token_digest) = 32),
            expires_at timestamptz NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            superseded_at timestamptz,
            consumed_at timestamptz,
            confirmed_key uuid,
            confirmed_digest bytea CHECK (octet_length(confirmed_digest) = 32),
            status text NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'sending', 'sent', 'skipped', 'failed')),
            lease uuid,
            next_attempt_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
            UNIQUE (kind, recipient_key, command_key),
            CHECK ((status = 'sending') = (lease IS NOT NULL)),
            CHECK (expires_at > created_at)
        );
        CREATE INDEX account_mail_dispatch ON mobile.account_mail (next_attempt_at, id)
            WHERE status IN ('queued', 'sending');
        CREATE INDEX account_mail_retention ON mobile.account_mail (created_at);
        CREATE INDEX account_mail_recipient ON mobile.account_mail
            (kind, recipient_key, created_at DESC);
        CREATE INDEX account_mail_account ON mobile.account_mail (user_id, kind);

        -- This platform-auth queue has no tenant relationship. Like mobile.session, the
        -- restricted runtime alone manages the rows without a preselected business.
        ALTER TABLE mobile.account_mail ENABLE ROW LEVEL SECURITY;
        CREATE POLICY account_mail_runtime ON mobile.account_mail TO mobile_runtime
            USING (true) WITH CHECK (true);
        GRANT SELECT, INSERT, DELETE ON mobile.account_mail TO mobile_runtime;
        GRANT UPDATE (user_id, token_digest, superseded_at, consumed_at, confirmed_key,
                      confirmed_digest, status, lease, next_attempt_at, attempts)
            ON mobile.account_mail TO mobile_runtime;
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE mobile.account_mail;
        REVOKE UPDATE (password_hash, email_verified_at) ON mobile.app_user FROM mobile_runtime;
        DROP INDEX mobile.step_up_grant_by_session;
        DROP INDEX mobile.session_by_user;
        ALTER TABLE mobile.session DROP COLUMN issued_at;
        ALTER TABLE mobile.app_user DROP COLUMN email_verified_at;
    """)
