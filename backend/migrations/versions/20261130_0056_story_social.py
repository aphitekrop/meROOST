"""Community stories, likes and archived discussions."""
from alembic import op
import sqlalchemy as sa
revision = "0056"
down_revision = "0055"
branch_labels = depends_on = None

def upgrade():
    # env.py uses a separate SQLite connection with foreign_keys=OFF, so batch
    # recreation retains existing story_views instead of cascading their deletion.
    with op.batch_alter_table("stories") as batch:
        batch.add_column(sa.Column("community_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_stories_community_id_communities", "communities", ["community_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_stories_community_id", ["community_id"])
    op.create_table("story_likes",
        sa.Column("story_id", sa.Integer(), sa.ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("story_comments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("story_id", sa.Integer(), sa.ForeignKey("stories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("text", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    for name in ("story_id", "author_id"):
        op.create_index("ix_story_comments_"+name, "story_comments", [name])

def downgrade():
    op.drop_table("story_comments")
    op.drop_table("story_likes")
    with op.batch_alter_table("stories") as batch:
        batch.drop_index("ix_stories_community_id")
        batch.drop_constraint("fk_stories_community_id_communities", type_="foreignkey")
        batch.drop_column("community_id")
