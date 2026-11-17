"""Add per-recipient voice and circle settings."""
from alembic import op
import sqlalchemy as sa

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade():
    for name in ("block_voice", "block_circle"):
        op.add_column("conversation_members", sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    with op.batch_alter_table("conversation_members") as batch:
        batch.drop_column("block_circle")
        batch.drop_column("block_voice")
