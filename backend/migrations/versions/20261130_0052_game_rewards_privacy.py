"""Game reward choices and independent achievement audience."""

from alembic import op
import sqlalchemy as sa

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "achievements_visibility",
            sa.String(16),
            nullable=False,
            server_default="everyone",
        ),
    )
    op.create_table(
        "game_loadouts",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("choices", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("game_loadouts")
    op.drop_column("users", "achievements_visibility")
