"""Add comment replies and reactions.

Revision ID: 0026
Revises: 0025
"""
import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


PLAIN_REPOSTS = """
    SELECT p.id, p.repost_of_id FROM posts p
    WHERE p.repost_of_id IS NOT NULL AND p.text = '' AND p.title = ''
      AND NOT EXISTS (SELECT 1 FROM post_media pm WHERE pm.post_id = p.id)
"""


def upgrade():
    with op.batch_alter_table("comments") as batch:
        batch.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_comments_parent_id_comments", "comments", ["parent_id"], ["id"],
            ondelete="SET NULL",
        )
    op.create_table(
        "comment_reactions",
        sa.Column("comment_id", sa.Integer(), sa.ForeignKey("comments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("value", sa.Integer(), nullable=False),
    )

    # Collect historical likes on the original. An explicit original dislike takes precedence.
    op.execute(sa.text(f"""
        WITH plain AS ({PLAIN_REPOSTS})
        INSERT INTO likes (user_id, post_id, created_at)
        SELECT l.user_id, plain.repost_of_id, MIN(l.created_at)
        FROM likes l JOIN plain ON l.post_id = plain.id
        WHERE NOT EXISTS (
            SELECT 1 FROM post_dislikes d WHERE d.user_id = l.user_id AND d.post_id = plain.repost_of_id
        )
        GROUP BY l.user_id, plain.repost_of_id
        ON CONFLICT (user_id, post_id) DO NOTHING
    """))
    op.execute(sa.text(f"DELETE FROM likes WHERE post_id IN (SELECT id FROM ({PLAIN_REPOSTS}) plain)"))
    op.execute(sa.text(f"""
        WITH plain AS ({PLAIN_REPOSTS})
        UPDATE posts SET likes_count = (SELECT COUNT(*) FROM likes WHERE likes.post_id = posts.id)
        WHERE id IN (SELECT id FROM plain UNION SELECT repost_of_id FROM plain)
    """))


def downgrade():
    op.drop_table("comment_reactions")
    with op.batch_alter_table("comments") as batch:
        batch.drop_constraint("fk_comments_parent_id_comments", type_="foreignkey")
        batch.drop_column("parent_id")
