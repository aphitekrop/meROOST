"""Private administrator test sessions, independent of earned progress."""

from alembic import op
import sqlalchemy as sa

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "admin_test_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
    )
    op.create_index(
        "ix_admin_test_sessions_user_id", "admin_test_sessions", ["user_id"]
    )


def downgrade():
    op.drop_index("ix_admin_test_sessions_user_id", table_name="admin_test_sessions")
    op.drop_table("admin_test_sessions")
