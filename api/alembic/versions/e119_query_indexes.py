"""Indexes for audit throttling and ordered catalog queries."""
from alembic import op

revision = "e119_query_indexes"
down_revision = "e118_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_audit_action_actor_created", "audit_events", ["action", "actor_name", "created_at"])
    op.create_index("ix_dpp_created_id", "dpp_records", ["created_at", "id"])
    op.create_index("ix_dpp_lot_created", "dpp_records", ["lot", "created_at"])
    op.create_index("ix_jobs_status_created", "anchor_jobs", ["status", "created_at"])


def downgrade():
    op.drop_index("ix_jobs_status_created", table_name="anchor_jobs")
    op.drop_index("ix_dpp_lot_created", table_name="dpp_records")
    op.drop_index("ix_dpp_created_id", table_name="dpp_records")
    op.drop_index("ix_audit_action_actor_created", table_name="audit_events")
