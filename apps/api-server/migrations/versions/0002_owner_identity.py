"""Owner sessions and device enrollment records."""
from alembic import op
import sqlalchemy as sa

revision = "0002_owner_identity"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "owners",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("username", sa.String(80), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "owner_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_owner_sessions_owner_id", "owner_sessions", ["owner_id"])
    op.create_index("ix_owner_sessions_token_hash", "owner_sessions", ["token_hash"])
    op.create_table(
        "devices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("public_key", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.Column("enrolled_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_devices_owner_id", "devices", ["owner_id"])
    op.create_table(
        "device_enrollments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_device_enrollments_owner_id", "device_enrollments", ["owner_id"])
    op.create_index("ix_device_enrollments_token_hash", "device_enrollments", ["token_hash"])

def downgrade() -> None:
    op.drop_index("ix_device_enrollments_token_hash", table_name="device_enrollments")
    op.drop_index("ix_device_enrollments_owner_id", table_name="device_enrollments")
    op.drop_table("device_enrollments")
    op.drop_index("ix_devices_owner_id", table_name="devices")
    op.drop_table("devices")
    op.drop_index("ix_owner_sessions_token_hash", table_name="owner_sessions")
    op.drop_index("ix_owner_sessions_owner_id", table_name="owner_sessions")
    op.drop_table("owner_sessions")
    op.drop_table("owners")
