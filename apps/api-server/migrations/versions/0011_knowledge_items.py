"""Create owner-scoped knowledge and context records."""
from alembic import op
import sqlalchemy as sa

revision = "0011_knowledge_items"
down_revision = "0010_agent_workflows"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("owners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("plan_id", sa.String(36), sa.ForeignKey("agent_plans.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False, server_default="note"),
        sa.Column("category", sa.String(32), nullable=False, server_default="general"),
        sa.Column("source_type", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("source_ref", sa.String(1000), nullable=True),
        sa.Column("tags_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("ai_context", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_items_owner_id", "knowledge_items", ["owner_id"])
    op.create_index("ix_knowledge_items_project_id", "knowledge_items", ["project_id"])
    op.create_index("ix_knowledge_items_plan_id", "knowledge_items", ["plan_id"])
    op.create_index("ix_knowledge_items_category", "knowledge_items", ["category"])
    op.create_index("ix_knowledge_items_status", "knowledge_items", ["status"])


def downgrade() -> None:
    op.drop_index("ix_knowledge_items_status", table_name="knowledge_items")
    op.drop_index("ix_knowledge_items_category", table_name="knowledge_items")
    op.drop_index("ix_knowledge_items_plan_id", table_name="knowledge_items")
    op.drop_index("ix_knowledge_items_project_id", table_name="knowledge_items")
    op.drop_index("ix_knowledge_items_owner_id", table_name="knowledge_items")
    op.drop_table("knowledge_items")
