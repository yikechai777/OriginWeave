"""Operator access, audit log, durable anchor jobs and external signing keys."""
from alembic import op
import sqlalchemy as sa

revision = "e118_operations"
down_revision = "d5d7cfc145e8"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    # Export and verify every key before removing the database column.
    from opendpp.signing_client import import_key, remote_issue
    from opendpp.vc import verify_credential
    for row in bind.execute(sa.text("SELECT did, private_key_bytes FROM suppliers")).mappings():
        import_key(row["did"], bytes(row["private_key_bytes"]))
        jwt, _ = remote_issue(did=row["did"], subject_id="urn:originweave:key-migration",
                              attestation_type="KeyMigrationCheck", claim={"migration": revision})
        if not verify_credential(jwt).valid:
            raise RuntimeError("Signing key migration verification failed")
    op.create_table("users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("username", sa.String(128), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False))
    op.create_table("supplier_grants",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id", ondelete="CASCADE"), primary_key=True))
    op.create_table("login_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table("audit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("actor_name", sa.String(128), nullable=False),
        sa.Column("action", sa.String(64), nullable=False, index=True),
        sa.Column("resource_id", sa.String(128), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table("anchor_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("record_id", sa.Uuid(), sa.ForeignKey("dpp_records.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("snapshot_hash", sa.LargeBinary(32), nullable=False),
        sa.Column("network", sa.String(256), nullable=False),
        sa.Column("chain", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, index=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("error", sa.Text()),
        sa.Column("raw_transaction", sa.LargeBinary()),
        sa.Column("tx_hash", sa.String(80)),
        sa.Column("nonce", sa.Integer()),
        sa.Column("proof_id", sa.Uuid(), sa.ForeignKey("anchor_proofs.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("record_id", "snapshot_hash", "network", name="uq_anchor_job_snapshot"))
    op.drop_column("suppliers", "private_key_bytes")


def downgrade():
    raise RuntimeError("Private keys are external. Restore a pre-migration backup to downgrade.")
