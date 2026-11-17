"""Архив видео и историй, голосовые сообщения и «кружочки»

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-02
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("media") as batch:
        batch.add_column(sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("available_until", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("waveform", sa.String(length=400), nullable=True))
        batch.create_index("ix_media_available_until", ["available_until"])


def downgrade() -> None:
    with op.batch_alter_table("media") as batch:
        batch.drop_index("ix_media_available_until")
        batch.drop_column("waveform")
        batch.drop_column("available_until")
        batch.drop_column("archived")
