"""Group covers, publisher identity and per-post member permissions."""
from alembic import op
import sqlalchemy as sa

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("communities", sa.Column("cover_url", sa.String(500), nullable=True))
    for name in ("as_community", "comments_members_only", "reposts_members_only"):
        op.add_column("posts", sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    for name in ("reposts_members_only", "comments_members_only", "as_community"):
        op.drop_column("posts", name)
    op.drop_column("communities", "cover_url")
