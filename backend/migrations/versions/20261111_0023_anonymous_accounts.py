"""anonymous accounts: optional email, recovery code, privacy onboarding flag

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-11
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    columns = {c["name"]: c for c in sa.inspect(op.get_bind()).get_columns("users")}
    if "recovery_hash" not in columns:
        op.add_column("users", sa.Column("recovery_hash", sa.String(length=255), nullable=False, server_default=""))
    if "privacy_chosen" not in columns:
        # У существующих аккаунтов стартовую анкету не показываем
        op.add_column("users", sa.Column("privacy_chosen", sa.Boolean(), nullable=False, server_default=sa.true()))
    if not columns["email"]["nullable"]:
        with op.batch_alter_table("users") as batch:
            batch.alter_column("email", existing_type=sa.String(length=255), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("privacy_chosen")
        batch.drop_column("recovery_hash")
