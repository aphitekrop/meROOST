"""GIF в сообщениях и комментариях

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-01
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("messages", "comments")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("gif_url", sa.String(length=500), nullable=True))
            batch.add_column(sa.Column("gif_width", sa.Integer(), nullable=True))
            batch.add_column(sa.Column("gif_height", sa.Integer(), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            for name in ("gif_height", "gif_width", "gif_url"):
                batch.drop_column(name)
