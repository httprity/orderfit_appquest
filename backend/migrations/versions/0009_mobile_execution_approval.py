"""Bind execution evidence to the exact approval."""

from alembic import op

revision = "0009_mobile_execution_approval"
down_revision = "0008_mobile_execution_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.bundle_approval
            ADD CONSTRAINT bundle_approval_evidence_key
            UNIQUE (business_id, bundle_id, id, order_id, bundle_hash);
        ALTER TABLE mobile.execution_run
            ADD CONSTRAINT execution_run_approval_evidence_fk
            FOREIGN KEY (business_id, bundle_id, approval_id, order_id, bundle_hash)
            REFERENCES mobile.bundle_approval (business_id, bundle_id, id, order_id, bundle_hash);
        ALTER TABLE mobile.execution_run DROP CONSTRAINT execution_run_approval_id_fkey;
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE mobile.execution_run
            ADD CONSTRAINT execution_run_approval_id_fkey
            FOREIGN KEY (approval_id) REFERENCES mobile.bundle_approval (id);
        ALTER TABLE mobile.execution_run DROP CONSTRAINT execution_run_approval_evidence_fk;
        ALTER TABLE mobile.bundle_approval DROP CONSTRAINT bundle_approval_evidence_key;
    """)
