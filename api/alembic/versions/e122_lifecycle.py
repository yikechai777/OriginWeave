"""Immutable published passport revisions and private drafts."""
import sqlalchemy as sa
from alembic import op

revision = "e122_lifecycle"
down_revision = "e121_email"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("dpp_records", sa.Column("status", sa.String(16), nullable=False, server_default="published"))
    op.add_column("dpp_records", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("dpp_records", sa.Column("previous_record_id", sa.Uuid(), nullable=True))
    op.add_column("dpp_records", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_dpp_previous", "dpp_records", "dpp_records", ["previous_record_id"], ["id"])
    op.execute("UPDATE dpp_records SET published_at = created_at")
    op.drop_constraint("uq_dpp_product_lot_serial", "dpp_records", type_="unique")
    op.create_unique_constraint("uq_dpp_identity_version", "dpp_records", ["product_id", "lot", "serial", "version"])
    op.create_index("ix_dpp_records_status", "dpp_records", ["status"])


def downgrade():
    raise RuntimeError("Lifecycle downgrade would discard revision history; restore a verified backup instead")
