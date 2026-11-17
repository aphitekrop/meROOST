"""Секретные чаты (сквозное шифрование) и дни активности для статистики

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-02
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("messages") as batch:
        batch.add_column(sa.Column("secret_payload", sa.Text(), nullable=True))

    op.create_table(
        "activity_days",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_activity_days_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "day", name=op.f("pk_activity_days")),
    )
    op.create_index(op.f("ix_activity_days_day"), "activity_days", ["day"])

    op.create_table(
        "e2e_devices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("public_key", sa.String(length=200), nullable=False),
        sa.Column("label", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_e2e_devices_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_e2e_devices")),
    )
    op.create_index(op.f("ix_e2e_devices_user_id"), "e2e_devices", ["user_id"])

    op.create_table(
        "secret_chats",
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("initiator_id", sa.Integer(), nullable=False),
        sa.Column("initiator_device_id", sa.Integer(), nullable=False),
        sa.Column("peer_id", sa.Integer(), nullable=False),
        sa.Column("peer_device_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], name=op.f("fk_secret_chats_conversation_id_conversations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["initiator_id"], ["users.id"], name=op.f("fk_secret_chats_initiator_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["peer_id"], ["users.id"], name=op.f("fk_secret_chats_peer_id_users"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["initiator_device_id"], ["e2e_devices.id"], name=op.f("fk_secret_chats_initiator_device_id_e2e_devices"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["peer_device_id"], ["e2e_devices.id"], name=op.f("fk_secret_chats_peer_device_id_e2e_devices"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("conversation_id", name=op.f("pk_secret_chats")),
    )


def downgrade() -> None:
    op.drop_table("secret_chats")
    op.drop_index(op.f("ix_e2e_devices_user_id"), table_name="e2e_devices")
    op.drop_table("e2e_devices")
    op.drop_index(op.f("ix_activity_days_day"), table_name="activity_days")
    op.drop_table("activity_days")
    with op.batch_alter_table("messages") as batch:
        batch.drop_column("secret_payload")
