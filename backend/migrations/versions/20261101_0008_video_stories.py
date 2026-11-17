"""Видео (обработка, обложка), ограничение видимости записи, истории

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("media") as batch:
        batch.add_column(sa.Column("kind", sa.String(length=8), nullable=False, server_default="image"))
        batch.add_column(sa.Column("status", sa.String(length=12), nullable=False, server_default="ready"))
        batch.add_column(sa.Column("duration", sa.Float(), nullable=True))
        batch.add_column(sa.Column("poster_path", sa.String(length=255), nullable=True))

    with op.batch_alter_table("posts") as batch:
        batch.add_column(sa.Column("audience", sa.String(length=16), nullable=True))

    op.create_table(
        "stories",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("media_id", sa.Integer(), nullable=False),
        sa.Column("caption", sa.String(length=300), nullable=False),
        sa.Column("audience", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_stories_author_id_users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["media_id"], ["media.id"], name=op.f("fk_stories_media_id_media"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stories")),
    )
    op.create_index(op.f("ix_stories_author_id"), "stories", ["author_id"])
    op.create_index(op.f("ix_stories_expires_at"), "stories", ["expires_at"])

    op.create_table(
        "story_views",
        sa.Column("story_id", sa.Integer(), nullable=False),
        sa.Column("viewer_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["story_id"], ["stories.id"], name=op.f("fk_story_views_story_id_stories"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["viewer_id"], ["users.id"], name=op.f("fk_story_views_viewer_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("story_id", "viewer_id", name=op.f("pk_story_views")),
    )


def downgrade() -> None:
    op.drop_table("story_views")
    op.drop_table("stories")
    with op.batch_alter_table("posts") as batch:
        batch.drop_column("audience")
    with op.batch_alter_table("media") as batch:
        for name in ("poster_path", "duration", "status", "kind"):
            batch.drop_column(name)
