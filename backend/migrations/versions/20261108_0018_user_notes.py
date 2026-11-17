"""user notes

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("alias", sa.String(64), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name=op.f("fk_user_notes_owner_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["users.id"], name=op.f("fk_user_notes_target_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_notes")),
        sa.UniqueConstraint("owner_id", "target_id", name="uq_user_notes_owner_target"),
    )
    op.create_index(op.f("ix_user_notes_owner_id"), "user_notes", ["owner_id"])
    op.create_index(op.f("ix_user_notes_target_id"), "user_notes", ["target_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_user_notes_target_id"), table_name="user_notes")
    op.drop_index(op.f("ix_user_notes_owner_id"), table_name="user_notes")
    op.drop_table("user_notes")
