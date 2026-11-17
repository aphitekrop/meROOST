"""post titles and dislikes

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-09
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("posts")}
    if "title" not in columns:
        op.add_column("posts", sa.Column("title", sa.String(length=120), nullable=False, server_default=""))
    if "dislikes_count" not in columns:
        op.add_column("posts", sa.Column("dislikes_count", sa.Integer(), nullable=False, server_default="0"))
    if "post_dislikes" not in inspector.get_table_names():
        op.create_table(
            "post_dislikes",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("post_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["post_id"], ["posts.id"], name=op.f("fk_post_dislikes_post_id_posts"), ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["user_id"], ["users.id"], name=op.f("fk_post_dislikes_user_id_users"), ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("user_id", "post_id", name=op.f("pk_post_dislikes")),
        )
        op.create_index(op.f("ix_post_dislikes_post_id"), "post_dislikes", ["post_id"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "post_dislikes" in inspector.get_table_names():
        op.drop_index(op.f("ix_post_dislikes_post_id"), table_name="post_dislikes")
        op.drop_table("post_dislikes")
    columns = {c["name"] for c in inspector.get_columns("posts")}
    with op.batch_alter_table("posts") as batch:
        if "dislikes_count" in columns:
            batch.drop_column("dislikes_count")
        if "title" in columns:
            batch.drop_column("title")
