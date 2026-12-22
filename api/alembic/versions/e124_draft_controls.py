"""Optimistic concurrency for retained draft history."""
import sqlalchemy as sa
from alembic import op

revision = "e124_draft_controls"
down_revision = "e123_account_security"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("dpp_records", sa.Column("edit_revision", sa.Integer(), nullable=False, server_default="1"))


def downgrade():
    # Older lifecycle code treats only draft as private. Retained discarded rows
    # must never be read by that code, so schema-only rollback is unsafe.
    raise RuntimeError(
        "Draft controls cannot be downgraded safely. Restore a verified matching database "
        "backup and application image together; older code can expose discarded drafts"
    )
