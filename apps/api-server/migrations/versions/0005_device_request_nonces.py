"""Durable nonce records for signed Local Agent requests."""
from alembic import op
import sqlalchemy as sa

revision = "0005_device_request_nonces"
down_revision = "0004_login_throttling"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "device_request_nonces",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("device_id", sa.String(36), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nonce", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("device_id", "nonce", name="uq_device_request_nonce"),
    )
    op.create_index("ix_device_request_nonces_device_id", "device_request_nonces", ["device_id"])
    op.create_index("ix_device_request_nonces_expires_at", "device_request_nonces", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_device_request_nonces_expires_at", table_name="device_request_nonces")
    op.drop_index("ix_device_request_nonces_device_id", table_name="device_request_nonces")
    op.drop_table("device_request_nonces")
