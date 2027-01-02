"""Bind leases to devices and record execution lifecycle."""
from alembic import op
import sqlalchemy as sa

revision = "0007_agent_execution_runtime"
down_revision = "0006_agent_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_jobs", sa.Column(
        "leased_device_id", sa.String(36),
        sa.ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    ))
    op.add_column("agent_jobs", sa.Column(
        "execution_started_at", sa.DateTime(timezone=True), nullable=True
    ))
    op.create_index("ix_agent_jobs_leased_device_id", "agent_jobs", ["leased_device_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_jobs_leased_device_id", table_name="agent_jobs")
    op.drop_column("agent_jobs", "execution_started_at")
    op.drop_column("agent_jobs", "leased_device_id")
