"""roost ai

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("ai_enabled", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("conversations", sa.Column("ai_consent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("conversations", sa.Column("ai_day", sa.Integer(), nullable=True))
    op.add_column("conversations", sa.Column("ai_used", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("ai_used")
        batch.drop_column("ai_day")
        batch.drop_column("ai_consent_at")
        batch.drop_column("ai_enabled")
