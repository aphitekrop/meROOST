"""Server-authoritative friend chess."""
from alembic import op
import sqlalchemy as sa
revision = "0055"
down_revision = "0054"
branch_labels = depends_on = None

def upgrade():
    op.create_table("chess_matches",
        sa.Column("id", sa.String(36), primary_key=True),
        *[sa.Column(name, sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False) for name in ("creator_id", "white_id", "black_id")],
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("moves", sa.JSON(), nullable=False),
        sa.Column("result", sa.String(16)), sa.Column("draw_by", sa.Integer()),
        sa.Column("emoji", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    for name in ("creator_id", "white_id", "black_id"):
        op.create_index("ix_chess_matches_" + name, "chess_matches", [name])

def downgrade():
    op.drop_table("chess_matches")
