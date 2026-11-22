"""Invitations, earned cosmetics and a permanent beta issuance switch."""
from alembic import op
import sqlalchemy as sa
revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("invite_code", sa.String(32), nullable=True))
        batch.add_column(sa.Column("inviter_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("show_invite_score", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("cosmetics", sa.JSON(), nullable=True))
        batch.create_unique_constraint("uq_users_invite_code", ["invite_code"])
        batch.create_foreign_key("fk_users_inviter", "users", ["inviter_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_users_inviter_id", ["inviter_id"])
    op.create_table("reward_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("granted_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.UniqueConstraint("user_id", "code"))
    op.create_index("ix_reward_grants_user_id", "reward_grants", ["user_id"])
    op.create_table("reward_control", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("beta_closed", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute("INSERT INTO reward_control (id, beta_closed) VALUES (1, false)")


def downgrade():
    op.drop_table("reward_grants")
    op.drop_table("reward_control")
    with op.batch_alter_table("users") as batch:
        batch.drop_index("ix_users_inviter_id")
        batch.drop_constraint("fk_users_inviter", type_="foreignkey")
        batch.drop_constraint("uq_users_invite_code", type_="unique")
        for name in ("cosmetics", "show_invite_score", "inviter_id", "invite_code"):
            batch.drop_column(name)
