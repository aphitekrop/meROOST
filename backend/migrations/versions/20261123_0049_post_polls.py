"""Anonymous post polls: private single-choice votes, public aggregates."""

from alembic import op
import sqlalchemy as sa

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "post_polls",
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("question", sa.String(240), nullable=False),
        sa.Column("options", sa.JSON(), nullable=False),
        sa.Column("closed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "poll_votes",
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("post_polls.post_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("option_index", sa.Integer(), nullable=False),
        sa.Column("voted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_poll_votes_user_id", "poll_votes", ["user_id"])


def downgrade():
    op.drop_index("ix_poll_votes_user_id", table_name="poll_votes")
    op.drop_table("poll_votes")
    op.drop_table("post_polls")
