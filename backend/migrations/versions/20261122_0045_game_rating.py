"""Personal results for the three casual games."""
from alembic import op
import sqlalchemy as sa
revision='0045'
down_revision='0044'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('game_results',
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),primary_key=True),
        sa.Column('run_id',sa.String(36),primary_key=True),
        sa.Column('game',sa.String(16),nullable=False),
        sa.Column('outcome',sa.String(8),nullable=False),
        sa.Column('points',sa.Integer(),nullable=False),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False))

def downgrade():
    op.drop_table('game_results')
