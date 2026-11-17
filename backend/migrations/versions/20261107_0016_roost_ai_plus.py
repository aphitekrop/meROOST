"""roost ai plus: usage counters, settings, ai history

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("ai_tokens", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("conversations", sa.Column("ai_cost_micro", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("conversations", sa.Column("ai_consent_v", sa.Integer(), nullable=False, server_default="0"))
    op.create_table(
        "roost_settings",
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("value", sa.Text(), nullable=False, server_default=""),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_roost_settings")),
    )
    op.create_table(
        "roost_ai_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_roost_ai_history_user_id_users"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roost_ai_history")),
    )
    op.create_index(op.f("ix_roost_ai_history_user_id"), "roost_ai_history", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_roost_ai_history_user_id"), table_name="roost_ai_history")
    op.drop_table("roost_ai_history")
    op.drop_table("roost_settings")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("ai_consent_v")
        batch.drop_column("ai_cost_micro")
        batch.drop_column("ai_tokens")
