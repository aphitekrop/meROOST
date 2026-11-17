"""roost support

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-07
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("support_status", sa.String(length=16), server_default="closed", nullable=False),
    )
    op.add_column(
        "conversations",
        sa.Column("support_opened_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "conversations",
        sa.Column("support_from_message_id", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    with op.batch_alter_table("conversations") as batch:
        batch.drop_column("support_from_message_id")
        batch.drop_column("support_opened_at")
        batch.drop_column("support_status")
