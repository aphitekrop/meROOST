"""antispam strikes, mutes and moderation journal

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-10
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("users")}
    if "muted_until" not in columns:
        op.add_column("users", sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True))
    if "spam_strikes" not in columns:
        op.add_column("users", sa.Column("spam_strikes", sa.Integer(), nullable=False, server_default="0"))
    if "spam_last_at" not in columns:
        op.add_column("users", sa.Column("spam_last_at", sa.DateTime(timezone=True), nullable=True))
    if "mod_events" not in inspector.get_table_names():
        op.create_table(
            "mod_events",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("actor_id", sa.Integer(), nullable=True),
            sa.Column("kind", sa.String(length=24), nullable=False),
            sa.Column("text", sa.String(length=1000), nullable=False),
            sa.Column("needs_review", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"], name=op.f("fk_mod_events_actor_id_users"), ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_mod_events_user_id_users"), ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_mod_events")),
        )
        op.create_index(op.f("ix_mod_events_user_id"), "mod_events", ["user_id"])
        op.create_index(op.f("ix_mod_events_kind"), "mod_events", ["kind"])
        op.create_index(op.f("ix_mod_events_needs_review"), "mod_events", ["needs_review"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "mod_events" in inspector.get_table_names():
        op.drop_table("mod_events")
    columns = {c["name"] for c in inspector.get_columns("users")}
    with op.batch_alter_table("users") as batch:
        for name in ("spam_last_at", "spam_strikes", "muted_until"):
            if name in columns:
                batch.drop_column(name)
