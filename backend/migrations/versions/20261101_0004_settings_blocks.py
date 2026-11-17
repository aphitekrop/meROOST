"""Настройки аккаунта, чёрный список, управление рекомендациями, тихие чаты

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Новые колонки users: (имя, тип, значение для уже существующих пользователей)
USER_COLUMNS = [
    ("token_version", sa.Integer(), "0"),
    ("posts_visibility", sa.String(length=16), "everyone"),
    ("messages_from", sa.String(length=16), "everyone"),
    ("comments_from", sa.String(length=16), "everyone"),
    ("show_online", sa.Boolean(), sa.true()),
    ("read_receipts", sa.Boolean(), sa.true()),
    ("searchable", sa.Boolean(), sa.true()),
    ("notify_likes", sa.Boolean(), sa.true()),
    ("notify_comments", sa.Boolean(), sa.true()),
    ("notify_follows", sa.Boolean(), sa.true()),
    ("notify_reposts", sa.Boolean(), sa.true()),
    ("desktop_notifications", sa.Boolean(), sa.false()),
    ("rec_people", sa.Boolean(), sa.true()),
    ("rec_communities", sa.Boolean(), sa.true()),
    ("theme", sa.String(length=16), "system"),
]


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        for name, type_, default in USER_COLUMNS:
            batch.add_column(sa.Column(name, type_, nullable=False, server_default=default))

    with op.batch_alter_table("conversation_members") as batch:
        batch.add_column(sa.Column("muted", sa.Boolean(), nullable=False, server_default=sa.false()))

    with op.batch_alter_table("community_members") as batch:
        batch.add_column(
            sa.Column("show_in_feed", sa.Boolean(), nullable=False, server_default=sa.true())
        )

    with op.batch_alter_table("communities") as batch:
        batch.add_column(
            sa.Column("comments_policy", sa.String(length=16), nullable=False, server_default="everyone")
        )

    op.create_table(
        "blocks",
        sa.Column("blocker_id", sa.Integer(), nullable=False),
        sa.Column("blocked_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["blocker_id"], ["users.id"], name=op.f("fk_blocks_blocker_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["blocked_id"], ["users.id"], name=op.f("fk_blocks_blocked_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("blocker_id", "blocked_id", name=op.f("pk_blocks")),
    )
    op.create_index(op.f("ix_blocks_blocked_id"), "blocks", ["blocked_id"])

    op.create_table(
        "rec_feedback",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_rec_feedback_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["post_id"], ["posts.id"], name=op.f("fk_rec_feedback_post_id_posts"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "post_id", name=op.f("pk_rec_feedback")),
    )

    op.create_table(
        "rec_mutes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=True),
        sa.Column("community_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_rec_mutes_user_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_rec_mutes_author_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["community_id"], ["communities.id"],
            name=op.f("fk_rec_mutes_community_id_communities"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rec_mutes")),
        sa.UniqueConstraint("user_id", "author_id", "community_id", name=op.f("uq_rec_mutes_user_id")),
    )
    op.create_index(op.f("ix_rec_mutes_user_id"), "rec_mutes", ["user_id"])


def downgrade() -> None:
    op.drop_table("rec_mutes")
    op.drop_table("rec_feedback")
    op.drop_table("blocks")
    with op.batch_alter_table("communities") as batch:
        batch.drop_column("comments_policy")
    with op.batch_alter_table("community_members") as batch:
        batch.drop_column("show_in_feed")
    with op.batch_alter_table("conversation_members") as batch:
        batch.drop_column("muted")
    with op.batch_alter_table("users") as batch:
        for name, _, _ in reversed(USER_COLUMNS):
            batch.drop_column(name)
