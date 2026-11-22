"""Separate achievement history/progress from the preserved cosmetic collection."""
from alembic import op
import sqlalchemy as sa
revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_comments_author_id", "comments", ["author_id"])
    op.add_column("users", sa.Column("achievement_showcase", sa.JSON(), nullable=True))
    op.create_table("achievement_grants",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("code", sa.String(48), primary_key=True),
        sa.Column("earned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table("achievement_state",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_index("ix_comments_author_id", table_name="comments")
    op.drop_table("achievement_state")
    op.drop_table("achievement_grants")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("achievement_showcase")
