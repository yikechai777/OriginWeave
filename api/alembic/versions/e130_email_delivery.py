"""Encrypted transactional email outbox."""
import sqlalchemy as sa
from alembic import op

revision = "e130_email_delivery"
down_revision = "e129_anchor_spend"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("email_deliveries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("challenge_id", sa.String(64), sa.ForeignKey("email_challenges.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("encrypted_code", sa.LargeBinary()),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(64)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)))
    op.create_index("ix_email_deliveries_status", "email_deliveries", ["status"])


def downgrade():
    raise RuntimeError("Restore a matching verified backup to retain email delivery history")
