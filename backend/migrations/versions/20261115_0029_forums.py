"""Create standalone forums with normal chat conversations."""
from alembic import op
import sqlalchemy as sa

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "forums",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("anonymous", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_forums_author_id", "forums", ["author_id"])
    op.create_table(
        "forum_media",
        sa.Column("forum_id", sa.Integer(), sa.ForeignKey("forums.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("media_id", sa.Integer(), sa.ForeignKey("media.id", ondelete="CASCADE"), primary_key=True, unique=True),
        sa.Column("position", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("forum_media")
    op.drop_table("forums")
    op.execute("DELETE FROM conversations WHERE kind = 'forum'")
