"""Durable Local Agent jobs and leases."""
from alembic import op
import sqlalchemy as sa

revision = "0006_agent_jobs"
down_revision = "0005_agent_request_nonces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_device_id", sa.String(36), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=True),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("resource", sa.String(300), nullable=False),
        sa.Column("parameters_json", sa.Text(), nullable=False),
        sa.Column("parameters_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending_approval"),
        sa.Column("approval_id", sa.String(36), sa.ForeignKey("approvals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lease_token_hash", sa.String(64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for column in ("owner_id", "target_device_id", "status", "lease_expires_at"):
        op.create_index(f"ix_agent_jobs_{column}", "agent_jobs", [column])


def downgrade() -> None:
    for column in ("lease_expires_at", "status", "target_device_id", "owner_id"):
        op.drop_index(f"ix_agent_jobs_{column}", table_name="agent_jobs")
    op.drop_table("agent_jobs")
