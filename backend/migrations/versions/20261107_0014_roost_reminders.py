"""roost reminders

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("roost_utc_offset", sa.Integer(), nullable=True))
    op.create_table(
        "roost_reminders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("remind_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fired_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"],
            name=op.f("fk_roost_reminders_conversation_id_conversations"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_roost_reminders_user_id_users"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roost_reminders")),
    )
    op.create_index(op.f("ix_roost_reminders_user_id"), "roost_reminders", ["user_id"])
    op.create_index(op.f("ix_roost_reminders_remind_at"), "roost_reminders", ["remind_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_roost_reminders_remind_at"), table_name="roost_reminders")
    op.drop_index(op.f("ix_roost_reminders_user_id"), table_name="roost_reminders")
    op.drop_table("roost_reminders")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("roost_utc_offset")
