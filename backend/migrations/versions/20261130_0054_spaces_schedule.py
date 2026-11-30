"""Community identity and durable scheduled publications."""
from alembic import op
import sqlalchemy as sa
revision = "0054"
down_revision = "0053"
branch_labels = depends_on = None

def upgrade():
    op.add_column("communities", sa.Column("theme", sa.String(16), nullable=False, server_default="default"))
    op.add_column("communities", sa.Column("rules", sa.String(4000), nullable=False, server_default=""))
    op.create_table("scheduled_posts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("community_id", sa.Integer(), sa.ForeignKey("communities.id", ondelete="CASCADE")),
        sa.Column("publish_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("error", sa.String(500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_scheduled_posts_author_id", "scheduled_posts", ["author_id"])
    op.create_index("ix_scheduled_posts_publish_at", "scheduled_posts", ["publish_at"])
    op.create_table("scheduled_media",
        sa.Column("schedule_id", sa.Integer(), sa.ForeignKey("scheduled_posts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("media_id", sa.Integer(), sa.ForeignKey("media.id", ondelete="CASCADE"), primary_key=True, unique=True))

def downgrade():
    op.drop_table("scheduled_media")
    op.drop_table("scheduled_posts")
    op.drop_column("communities", "rules")
    op.drop_column("communities", "theme")
