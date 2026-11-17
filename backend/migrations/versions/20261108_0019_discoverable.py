"""discoverable

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-08
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_column() -> bool:
    return "discoverable" in {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}


def upgrade() -> None:
    if not _has_column():
        op.add_column(
            "users",
            sa.Column("discoverable", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    if _has_column():
        with op.batch_alter_table("users") as batch:
            batch.drop_column("discoverable")
