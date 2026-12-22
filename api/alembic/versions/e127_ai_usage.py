"""Persistent AI rate and reservation accounting."""
import sqlalchemy as sa
from alembic import op

revision = "e127_ai_usage"
down_revision = "e126_withdrawals"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ai_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("endpoint", sa.String(16), nullable=False),
        sa.Column("cached", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_ai_requests_created_at", "ai_requests", ["created_at"])
    op.create_index("ix_ai_requests_actor_created", "ai_requests", ["actor_hash", "created_at"])
    op.create_index("ix_ai_requests_user_created", "ai_requests", ["user_id", "created_at"])
    op.create_table("ai_reservations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("request_id", sa.Uuid(), sa.ForeignKey("ai_requests.id"), nullable=False, unique=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("endpoint", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("input_tokens_reserved", sa.Integer(), nullable=False),
        sa.Column("output_tokens_reserved", sa.Integer(), nullable=False),
        sa.Column("cost_microusd_reserved", sa.BigInteger()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_ai_reservations_created_at", "ai_reservations", ["created_at"])
    op.create_index("ix_ai_reservations_state_expiry", "ai_reservations", ["status", "expires_at"])


def downgrade():
    raise RuntimeError("AI accounting history must be retained; restore a verified backup instead")
