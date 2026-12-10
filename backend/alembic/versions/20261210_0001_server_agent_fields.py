"""add server agent and threshold fields

Revision ID: 20261210_0001
Revises:
Create Date: 2026-12-10
"""
from alembic import op
import sqlalchemy as sa

revision = "20261210_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("servers", sa.Column("agent_token", sa.String(length=64), nullable=True))
    op.add_column("servers", sa.Column("last_seen_at", sa.DateTime(), nullable=True))
    op.add_column("servers", sa.Column("cpu_warning", sa.Float(), nullable=True, server_default="75"))
    op.add_column("servers", sa.Column("cpu_critical", sa.Float(), nullable=True, server_default="90"))
    op.add_column("servers", sa.Column("memory_warning", sa.Float(), nullable=True, server_default="80"))
    op.add_column("servers", sa.Column("memory_critical", sa.Float(), nullable=True, server_default="90"))
    op.create_index("ix_servers_agent_token", "servers", ["agent_token"], unique=True)
    op.create_index("ix_servers_last_seen_at", "servers", ["last_seen_at"])


def downgrade() -> None:
    op.drop_index("ix_servers_last_seen_at", table_name="servers")
    op.drop_index("ix_servers_agent_token", table_name="servers")
    op.drop_column("servers", "memory_critical")
    op.drop_column("servers", "memory_warning")
    op.drop_column("servers", "cpu_critical")
    op.drop_column("servers", "cpu_warning")
    op.drop_column("servers", "last_seen_at")
    op.drop_column("servers", "agent_token")
