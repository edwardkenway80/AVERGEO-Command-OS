"""Create owner-reviewed agent plans and ordered plan steps."""
from alembic import op
import sqlalchemy as sa

revision = "0009_agent_plans"
down_revision = "0008_agent_heartbeat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_plans_owner_id", "agent_plans", ["owner_id"])
    op.create_index("ix_agent_plans_status", "agent_plans", ["status"])
    op.create_table(
        "agent_plan_steps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("agent_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("resource", sa.String(300), nullable=False),
        sa.Column("parameters_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("dependencies_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False),
        sa.Column("impact", sa.String(16), nullable=False),
        sa.Column("risk", sa.String(16), nullable=False),
        sa.Column("policy_decision", sa.String(24), nullable=False),
        sa.Column("policy_reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="planned"),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("agent_jobs.id", ondelete="SET NULL"), nullable=True),
    )
    op.create_index("ix_agent_plan_steps_plan_id", "agent_plan_steps", ["plan_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_plan_steps_plan_id", table_name="agent_plan_steps")
    op.drop_table("agent_plan_steps")
    op.drop_index("ix_agent_plans_status", table_name="agent_plans")
    op.drop_index("ix_agent_plans_owner_id", table_name="agent_plans")
    op.drop_table("agent_plans")
