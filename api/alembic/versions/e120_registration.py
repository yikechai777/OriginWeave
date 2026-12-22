"""Ownership for self-service product accounts. Existing products stay unassigned."""
import sqlalchemy as sa
from alembic import op

revision = "e120_registration"
down_revision = "e119_query_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("products", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_products_owner", "products", "users", ["owner_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_products_owner_id", "products", ["owner_id"])


def downgrade():
    op.drop_index("ix_products_owner_id", table_name="products")
    op.drop_constraint("fk_products_owner", "products", type_="foreignkey")
    op.drop_column("products", "owner_id")
