"""Multiple poll choices and explicit opt-in game rankings."""

from alembic import op
import sqlalchemy as sa

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "post_polls",
        sa.Column("multiple", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "poll_choices",
        sa.Column("post_id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("option_index", sa.Integer(), primary_key=True),
        sa.ForeignKeyConstraint(
            ["post_id", "user_id"],
            ["poll_votes.post_id", "poll_votes.user_id"],
            ondelete="CASCADE",
        ),
    )
    op.execute(
        "INSERT INTO poll_choices (post_id,user_id,option_index) SELECT post_id,user_id,option_index FROM poll_votes"
    )
    op.create_table(
        "game_visibility",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("global_visible", sa.Boolean(), nullable=True),
        sa.Column("friends_visible", sa.Boolean(), nullable=True),
    )


def downgrade():
    op.drop_table("game_visibility")
    op.drop_table("poll_choices")
    op.drop_column("post_polls", "multiple")
