"""Bind leases to devices and record execution lifecycle."""
from alembic import op
import sqlalchemy as sa

revision = "0007_agent_execution_runtime"
down_revision = "0006_agent_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Batch mode keeps this migration compatible with SQLite as well as PostgreSQL.
    with op.batch_alter_table("agent_jobs") as batch_op:
        batch_op.add_column(sa.Column("leased_device_id", sa.String(36), nullable=True))
        batch_op.add_column(sa.Column("execution_started_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_foreign_key(
            "fk_agent_jobs_leased_device_id_devices",
            "devices", ["leased_device_id"], ["id"], ondelete="SET NULL"
        )
        batch_op.create_index("ix_agent_jobs_leased_device_id", ["leased_device_id"])


def downgrade() -> None:
    with op.batch_alter_table("agent_jobs") as batch_op:
        batch_op.drop_index("ix_agent_jobs_leased_device_id")
        batch_op.drop_constraint("fk_agent_jobs_leased_device_id_devices", type_="foreignkey")
        batch_op.drop_column("execution_started_at")
        batch_op.drop_column("leased_device_id")
