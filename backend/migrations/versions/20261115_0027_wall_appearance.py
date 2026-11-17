"""Store account appearance and saved wall media.

Revision ID: 0027
Revises: 0026
"""
import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("appearance", sa.JSON(none_as_null=True), nullable=True))
    op.add_column("users", sa.Column("wall_public", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "wall_pins",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("media_id", sa.Integer(), sa.ForeignKey("media.id", ondelete="CASCADE"), primary_key=True),
    )


def downgrade():
    op.drop_table("wall_pins")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("wall_public")
        batch.drop_column("appearance")
