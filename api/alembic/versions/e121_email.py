"""Verified email accounts and single-use challenges."""

import sqlalchemy as sa
from alembic import op

revision = "e121_email"
down_revision = "e120_registration"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("email", sa.String(254), nullable=True))
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "users",
        sa.Column("registration_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_unique_constraint("uq_users_email", "users", ["email"])
    op.create_table(
        "email_challenges",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("consumed", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_email_challenges_user_id", "email_challenges", ["user_id"])
    op.create_index("ix_email_challenges_email", "email_challenges", ["email"])


def downgrade():
    op.drop_table("email_challenges")
    op.drop_constraint("uq_users_email", "users", type_="unique")
    op.drop_column("users", "registration_pending")
    op.drop_column("users", "email_verified")
    op.drop_column("users", "email")
