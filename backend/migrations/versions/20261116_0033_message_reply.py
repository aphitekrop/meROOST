"""Add chat reply links."""
from alembic import op
import sqlalchemy as sa

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("reply_to_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_messages_reply_to_id_messages", "messages", ["reply_to_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_messages_reply_to_id", ["reply_to_id"])


def downgrade():
    with op.batch_alter_table("messages") as batch:
        batch.drop_index("ix_messages_reply_to_id")
        batch.drop_constraint("fk_messages_reply_to_id_messages", type_="foreignkey")
        batch.drop_column("reply_to_id")
