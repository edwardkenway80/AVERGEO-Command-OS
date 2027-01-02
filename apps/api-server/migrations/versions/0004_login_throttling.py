"""Persisted owner login throttling window."""
from alembic import op
import sqlalchemy as sa

revision = "0004_login_throttling"
down_revision = "0003_device_trust_approvals"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("username_key", sa.String(160), nullable=False),
        sa.Column("remote_host", sa.String(128), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_login_attempts_username_key", "login_attempts", ["username_key"])
    op.create_index("ix_login_attempts_remote_host", "login_attempts", ["remote_host"])
    op.create_index("ix_login_attempts_attempted_at", "login_attempts", ["attempted_at"])
    op.create_index(
        "ix_login_attempts_window",
        "login_attempts",
        ["username_key", "remote_host", "attempted_at"],
    )

def downgrade() -> None:
    op.drop_index("ix_login_attempts_window", table_name="login_attempts")
    op.drop_index("ix_login_attempts_attempted_at", table_name="login_attempts")
    op.drop_index("ix_login_attempts_remote_host", table_name="login_attempts")
    op.drop_index("ix_login_attempts_username_key", table_name="login_attempts")
    op.drop_table("login_attempts")
