"""Сообщества и каналы, уведомления, групповые чаты, просмотры постов

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---------- Сообщества ----------
    op.create_table(
        "communities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("avatar_url", sa.String(length=500), nullable=True),
        sa.Column("members_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_communities")),
    )
    op.create_index(op.f("ix_communities_slug"), "communities", ["slug"], unique=True)

    op.create_table(
        "community_members",
        sa.Column("community_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["community_id"], ["communities.id"],
            name=op.f("fk_community_members_community_id_communities"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_community_members_user_id_users"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("community_id", "user_id", name=op.f("pk_community_members")),
    )
    op.create_index(op.f("ix_community_members_user_id"), "community_members", ["user_id"])

    # Посты на стене сообщества
    with op.batch_alter_table("posts") as batch:
        batch.add_column(sa.Column("community_id", sa.Integer(), nullable=True))
        batch.create_index(batch.f("ix_posts_community_id"), ["community_id"])
        batch.create_foreign_key(
            batch.f("fk_posts_community_id_communities"),
            "communities", ["community_id"], ["id"], ondelete="CASCADE",
        )

    # ---------- Групповые чаты ----------
    with op.batch_alter_table("conversations") as batch:
        batch.add_column(sa.Column("title", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("avatar_url", sa.String(length=500), nullable=True))
    with op.batch_alter_table("conversation_members") as batch:
        # server_default — чтобы у уже существующих строк появилось значение
        batch.add_column(
            sa.Column("role", sa.String(length=16), nullable=False, server_default="member")
        )

    # ---------- Уведомления ----------
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=True),
        sa.Column("comment_id", sa.Integer(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_notifications_user_id_users"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"],
            name=op.f("fk_notifications_actor_id_users"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"], ["posts.id"],
            name=op.f("fk_notifications_post_id_posts"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"], ["comments.id"],
            name=op.f("fk_notifications_comment_id_comments"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"])

    # ---------- Просмотры (сигналы для рекомендаций) ----------
    op.create_table(
        "post_views",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("post_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"],
            name=op.f("fk_post_views_user_id_users"), ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"], ["posts.id"],
            name=op.f("fk_post_views_post_id_posts"), ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "post_id", name=op.f("pk_post_views")),
    )
    op.create_index(op.f("ix_post_views_post_id"), "post_views", ["post_id"])


def downgrade() -> None:
    op.drop_table("post_views")
    op.drop_table("notifications")
    with op.batch_alter_table("conversation_members") as batch:
        batch.drop_column("role")
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("avatar_url")
        batch.drop_column("title")
    with op.batch_alter_table("posts") as batch:
        batch.drop_constraint(batch.f("fk_posts_community_id_communities"), type_="foreignkey")
        batch.drop_index(batch.f("ix_posts_community_id"))
        batch.drop_column("community_id")
    op.drop_table("community_members")
    op.drop_table("communities")
