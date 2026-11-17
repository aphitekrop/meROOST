"""Require users to reconfirm privacy defaults.

Revision ID: 0025
Revises: 0024
"""
from collections.abc import Sequence
from alembic import op
import sqlalchemy as sa

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Historical records do not reliably distinguish a deliberate privacy choice
    # from the old ORM default. Fail closed: existing accounts must reconfirm.
    op.execute(sa.text("""
        UPDATE users SET
            privacy_chosen = FALSE,
            profile_visibility = 'nobody',
            posts_visibility = 'nobody',
            messages_from = 'following',
            comments_from = 'nobody',
            show_online = FALSE,
            read_receipts = FALSE,
            searchable = FALSE,
            discoverable = FALSE
    """))


def downgrade() -> None:
    # Deliberately do not reopen accounts automatically on downgrade.
    pass
