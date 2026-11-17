"""Keep the repost type when its original post is deleted."""
from alembic import op
import sqlalchemy as sa

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("posts", sa.Column("is_repost", sa.Boolean(), server_default=sa.false(), nullable=False))
    posts = sa.table("posts", sa.column("repost_of_id"), sa.column("is_repost", sa.Boolean()))
    op.execute(posts.update().where(posts.c.repost_of_id.is_not(None)).values(is_repost=True))


def downgrade():
    with op.batch_alter_table("posts") as batch:
        batch.drop_column("is_repost")
