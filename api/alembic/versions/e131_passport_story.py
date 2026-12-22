"""Version notes and version-bound document declaration references."""
import sqlalchemy as sa
from alembic import op

revision = "e131_passport_story"
down_revision = "e130_email_delivery"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("dpp_records", sa.Column("change_summary", sa.String(1000)))
    op.add_column("record_attachments", sa.Column("is_cover", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("record_attachments", sa.Column("claim_links", sa.JSON(), server_default=sa.text("'{}'"), nullable=False))


def downgrade():
    raise RuntimeError("Version metadata and evidence references must be retained")
