"""Add stickers to post comments."""
from alembic import op
import sqlalchemy as sa

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("comments", sa.Column("sticker_id", sa.Integer()))
    op.add_column("comments", sa.Column("sticker_pack_id", sa.Integer()))


def downgrade():
    with op.batch_alter_table("comments") as batch:
        batch.drop_column("sticker_pack_id")
        batch.drop_column("sticker_id")
