"""Coarse daily client categories; old visits remain unclassified."""
from alembic import op
import sqlalchemy as sa
revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("activity_days", sa.Column("used_android", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("activity_days", sa.Column("used_web", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    with op.batch_alter_table("activity_days") as batch:
        batch.drop_column("used_web")
        batch.drop_column("used_android")
