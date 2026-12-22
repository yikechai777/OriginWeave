"""Version-bound product images and evidence files."""
import sqlalchemy as sa
from alembic import op

revision = "e128_attachments"
down_revision = "e127_ai_usage"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "record_attachments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("record_id", sa.Uuid(), sa.ForeignKey("dpp_records.id"), nullable=False),
        sa.Column("uploader_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("source_attachment_id", sa.Uuid(), sa.ForeignKey("record_attachments.id")),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("visibility", sa.String(16), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_name", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_record_attachments_record_id", "record_attachments", ["record_id"])
    op.create_index("ix_record_attachments_storage_name", "record_attachments", ["storage_name"])


def downgrade():
    raise RuntimeError("Restore a matching verified database and attachment backup instead of dropping version evidence")
