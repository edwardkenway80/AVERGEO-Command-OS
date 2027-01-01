"""Device challenges and exact-parameter approval records."""
from alembic import op
import sqlalchemy as sa

revision = "0003_device_trust_approvals"
down_revision = "0002_owner_identity"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "device_challenges",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("device_id", sa.String(36), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("challenge_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_device_challenges_device_id", "device_challenges", ["device_id"])
    op.create_table(
        "approvals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("resource", sa.String(300), nullable=False),
        sa.Column("parameters_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_approvals_owner_id", "approvals", ["owner_id"])

def downgrade() -> None:
    op.drop_index("ix_approvals_owner_id", table_name="approvals")
    op.drop_table("approvals")
    op.drop_index("ix_device_challenges_device_id", table_name="device_challenges")
    op.drop_table("device_challenges")
