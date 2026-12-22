"""Retain withdrawn passports and revoked credential evidence."""
import sqlalchemy as sa
from alembic import op
revision = "e126_withdrawals"
down_revision = "e125_claims"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("dpp_records", sa.Column("private_owner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_dpp_private_owner", "dpp_records", "users", ["private_owner_id"], ["id"], ondelete="SET NULL")
    op.execute("UPDATE dpp_records SET private_owner_id = products.owner_id FROM products WHERE dpp_records.product_id = products.id AND dpp_records.status IN ('draft', 'discarded')")
    for table, prefix in (("dpp_records", "withdraw"), ("verifiable_credentials", "revok")):
        reason = "withdrawal_reason" if prefix == "withdraw" else "revocation_reason"
        when = "withdrawn_at" if prefix == "withdraw" else "revoked_at"
        who = "withdrawn_by" if prefix == "withdraw" else "revoked_by"
        op.add_column(table, sa.Column(reason, sa.String(1000), nullable=True))
        op.add_column(table, sa.Column(when, sa.DateTime(timezone=True), nullable=True))
        op.add_column(table, sa.Column(who, sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_" + table + "_" + who, table, "users", [who], ["id"], ondelete="SET NULL")


def downgrade():
    raise RuntimeError("Withdrawal and revocation cannot be downgraded safely; restore a verified matching backup and application image")
