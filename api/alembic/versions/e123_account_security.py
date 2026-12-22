"""Independent public session identifiers and bounded device summaries."""

import sqlalchemy as sa

from alembic import op

revision = "e123_account_security"
down_revision = "e122_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "login_sessions",
        sa.Column("id", sa.Uuid(), nullable=False, server_default=sa.text("gen_random_uuid()")),
    )
    op.create_index("ix_login_sessions_id", "login_sessions", ["id"], unique=True)
    op.alter_column("login_sessions", "id", server_default=None)
    op.add_column(
        "login_sessions", sa.Column("user_agent", sa.String(256), nullable=False, server_default="")
    )


def downgrade():
    op.drop_column("login_sessions", "user_agent")
    op.drop_index("ix_login_sessions_id", table_name="login_sessions")
    op.drop_column("login_sessions", "id")
