"""Подтверждение правил и возраста; очередь удаления файлов."""
from alembic import op
import sqlalchemy as sa
revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("rules_accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("rules_version", sa.String(32), nullable=True))
    op.add_column("users", sa.Column("age_confirmed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table("file_deletions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("path", sa.String(500), nullable=False),
        sa.Column("area", sa.String(16), nullable=False))


def downgrade():
    op.drop_table("file_deletions")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("age_confirmed_at")
        batch.drop_column("rules_version")
        batch.drop_column("rules_accepted_at")
