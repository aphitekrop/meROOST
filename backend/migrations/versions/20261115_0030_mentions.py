"""Add mention privacy and notification destinations."""
from alembic import op
import sqlalchemy as sa

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("mentions_from", sa.String(16), nullable=False, server_default="friends"))
    with op.batch_alter_table("notifications") as batch:
        for column, target in (("forum_id", "forums"), ("message_id", "messages")):
            batch.add_column(sa.Column(column, sa.Integer(), nullable=True))
            batch.create_foreign_key(f"fk_notifications_{column}_{target}", target, [column], ["id"], ondelete="CASCADE")


def downgrade():
    with op.batch_alter_table("notifications") as batch:
        for column, target in (("message_id", "messages"), ("forum_id", "forums")):
            batch.drop_constraint(f"fk_notifications_{column}_{target}", type_="foreignkey")
            batch.drop_column(column)
    with op.batch_alter_table("users") as batch:
        batch.drop_column("mentions_from")
