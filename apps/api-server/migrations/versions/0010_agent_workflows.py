"""Persist bounded agent workflow orchestration results."""
from alembic import op
import sqlalchemy as sa

revision = "0010_agent_workflows"
down_revision = "0009_agent_plans"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_workflow_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("agent_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("rounds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("plan_id", name="uq_agent_workflow_runs_plan_id"),
    )
    op.create_index("ix_agent_workflow_runs_plan_id", "agent_workflow_runs", ["plan_id"])
    op.create_index("ix_agent_workflow_runs_owner_id", "agent_workflow_runs", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_workflow_runs_owner_id", table_name="agent_workflow_runs")
    op.drop_index("ix_agent_workflow_runs_plan_id", table_name="agent_workflow_runs")
    op.drop_table("agent_workflow_runs")
