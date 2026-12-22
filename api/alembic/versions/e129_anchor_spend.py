"""Persistent conservative transaction spending and wallet health."""
import sqlalchemy as sa
from alembic import op

revision = "e129_anchor_spend"
down_revision = "e128_attachments"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("anchor_spend",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), sa.ForeignKey("anchor_jobs.id"), nullable=False),
        sa.Column("tx_hash", sa.String(80), nullable=False, unique=True),
        sa.Column("fee_wei", sa.Numeric(78, 0), nullable=False),
        sa.Column("chain_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_anchor_spend_job_id", "anchor_spend", ["job_id"])
    op.create_index("ix_anchor_spend_created_at", "anchor_spend", ["created_at"])
    op.create_table("anchor_wallet_health",
        sa.Column("network", sa.String(256), primary_key=True),
        sa.Column("balance_wei", sa.Numeric(78, 0)),
        sa.Column("chain_id", sa.BigInteger()),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available", sa.Boolean(), nullable=False))


def downgrade():
    raise RuntimeError("Restore a matching verified backup; spending reservations must be retained")
