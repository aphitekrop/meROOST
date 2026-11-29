"""Separate game awards and optional round metadata; shared profile showcase."""

from alembic import op
import sqlalchemy as sa

revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("game_results", sa.Column("details", sa.JSON(), nullable=True))
    op.create_table(
        "game_achievement_grants",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("code", sa.String(48), primary_key=True),
        sa.Column("earned_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("game_achievement_grants")
    op.drop_column("game_results", "details")
