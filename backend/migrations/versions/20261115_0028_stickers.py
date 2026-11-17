"""Add shared sticker packs and message references.

Revision ID: 0028
Revises: 0027
"""
import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sticker_packs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(48), nullable=False),
        sa.Column("name_key", sa.String(144), unique=True, nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_sticker_packs_owner_id", "sticker_packs", ["owner_id"])
    op.create_table(
        "stickers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pack_id", sa.Integer(), sa.ForeignKey("sticker_packs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("image", sa.LargeBinary(), nullable=False),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_stickers_pack_id", "stickers", ["pack_id"])
    op.create_table(
        "sticker_collection",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("pack_id", sa.Integer(), sa.ForeignKey("sticker_packs.id", ondelete="CASCADE"), primary_key=True),
    )
    op.add_column("messages", sa.Column("sticker_id", sa.Integer()))
    op.add_column("messages", sa.Column("sticker_pack_id", sa.Integer()))


def downgrade():
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("sticker_id")
        batch.drop_column("sticker_pack_id")
    op.drop_table("sticker_collection")
    op.drop_table("stickers")
    op.drop_table("sticker_packs")
