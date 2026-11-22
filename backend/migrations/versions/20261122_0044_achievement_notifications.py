"""Persistent achievement inbox with one notification per user and achievement."""
from alembic import op
import sqlalchemy as sa
revision = '0044'
down_revision = '0043'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('notifications', sa.Column('achievement_code', sa.String(32), nullable=True))
    op.create_index('uq_notifications_user_achievement', 'notifications', ['user_id','achievement_code'], unique=True)


def downgrade():
    op.drop_index('uq_notifications_user_achievement', table_name='notifications')
    op.drop_column('notifications', 'achievement_code')
