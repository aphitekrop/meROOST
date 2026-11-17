"""Обращения о данных и учёт удаления файлов."""
from alembic import op
import sqlalchemy as sa
revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("erasure_receipts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("account_created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    with op.batch_alter_table("file_deletions") as batch:
        batch.add_column(sa.Column("receipt_id", sa.String(32), nullable=True))
        batch.add_column(sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("last_error", sa.String(64), nullable=False, server_default=""))
        batch.add_column(sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_file_deletions_receipt_id_erasure_receipts", "erasure_receipts", ["receipt_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_file_deletions_receipt_id", ["receipt_id"])
        batch.create_index("ix_file_deletions_next_attempt_at", ["next_attempt_at"])
    op.create_table("privacy_requests",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("contact", sa.Text(), nullable=False),
        sa.Column("response", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("extended_at", sa.DateTime(timezone=True)),
        sa.Column("extension_reason", sa.Text(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)))
    op.create_index("ix_privacy_requests_user_id", "privacy_requests", ["user_id"])

    op.create_table("privacy_request_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.String(32), sa.ForeignKey("privacy_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_privacy_request_events_request_id", "privacy_request_events", ["request_id"])


def downgrade():
    op.drop_table("privacy_request_events")
    op.drop_table("privacy_requests")
    with op.batch_alter_table("file_deletions") as batch:
        batch.drop_index("ix_file_deletions_receipt_id")
        batch.drop_index("ix_file_deletions_next_attempt_at")
        batch.drop_constraint("fk_file_deletions_receipt_id_erasure_receipts", type_="foreignkey")
        for name in ("receipt_id", "attempts", "last_error", "next_attempt_at"):
            batch.drop_column(name)
    op.drop_table("erasure_receipts")
