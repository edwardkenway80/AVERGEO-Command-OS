"""Add Local Agent heartbeat and runtime metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0008_agent_heartbeat"
down_revision = "0007_agent_execution_runtime"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("devices", sa.Column("last_ip", sa.String(128), nullable=True))
    op.add_column("devices", sa.Column("agent_version", sa.String(40), nullable=True))
    op.add_column("devices", sa.Column("agent_status", sa.String(20), nullable=True))
    op.add_column("devices", sa.Column("capabilities_json", sa.Text(), nullable=True))
    op.create_index("ix_devices_last_seen_at", "devices", ["last_seen_at"])


def downgrade() -> None:
    op.drop_index("ix_devices_last_seen_at", table_name="devices")
    op.drop_column("devices", "capabilities_json")
    op.drop_column("devices", "agent_status")
    op.drop_column("devices", "agent_version")
    op.drop_column("devices", "last_ip")
    op.drop_column("devices", "last_seen_at")
