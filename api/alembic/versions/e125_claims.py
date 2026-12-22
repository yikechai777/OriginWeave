"""Private evidence, reviewed GTIN ownership and supplier verification."""

import sqlalchemy as sa

from alembic import op

revision = "e125_claims"
down_revision = "e124_draft_controls"
branch_labels = None
depends_on = None


def review_columns(target, target_type):
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(target, target_type, nullable=False),
        sa.Column("requestor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("legal_name", sa.String(255), nullable=False),
        sa.Column("contact", sa.String(254), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("evidence_url", sa.String(2048)),
        sa.Column("registration_id", sa.String(255)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("review_reason", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
    ]


def upgrade():
    op.add_column(
        "products",
        sa.Column("ownership_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "products",
        sa.Column(
            "verified_owner_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", name="fk_product_verified_owner", ondelete="SET NULL"),
        ),
    )
    op.add_column(
        "suppliers",
        sa.Column(
            "verification_status", sa.String(32), nullable=False, server_default="unverified"
        ),
    )
    op.create_table("gtin_claims", *review_columns("gtin", sa.String(14)))
    op.create_table(
        "supplier_reviews",
        *review_columns("supplier_id", sa.Uuid()),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"]),
    )
    for table, target in [("gtin_claims", "gtin"), ("supplier_reviews", "supplier_id")]:
        for column in [target, "requestor_id", "status"]:
            op.create_index(f"ix_{table}_{column}", table, [column])
    # A GTIN can have only one effective approval. Previous approvals remain as superseded history.
    op.create_index(
        "uq_gtin_claim_approved",
        "gtin_claims",
        ["gtin"],
        unique=True,
        postgresql_where=sa.text("status = 'approved'"),
    )


def downgrade():
    raise RuntimeError(
        "Reviewed ownership cannot be downgraded into an application that publishes unverified ownership. Restore a matching verified backup and image together."
    )
