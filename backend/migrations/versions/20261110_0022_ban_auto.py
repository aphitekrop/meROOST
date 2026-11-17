"""ban_auto: automatic antispam restriction without public badge

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-10
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}
    if "ban_auto" not in columns:
        op.add_column("users", sa.Column("ban_auto", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}
    if "ban_auto" in columns:
        with op.batch_alter_table("users") as batch:
            batch.drop_column("ban_auto")
