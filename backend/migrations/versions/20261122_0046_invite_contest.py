"""Invitation contest: participation, frozen results and separate prizes."""
from alembic import op
import sqlalchemy as sa
revision='0046'
down_revision='0045'
branch_labels=None
depends_on=None

def upgrade():
    state=op.create_table('contest_state',sa.Column('id',sa.Integer(),primary_key=True),sa.Column('finalized',sa.Boolean(),nullable=False,server_default=sa.false()))
    op.bulk_insert(state,[dict(id=1,finalized=False)])
    op.create_table('contest_entries',
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),primary_key=True),
        sa.Column('opted_out',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column('excluded',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column('reason',sa.String(500),nullable=False,server_default=''))
    op.create_table('contest_results',
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),primary_key=True),
        sa.Column('place',sa.Integer(),nullable=False,unique=True),
        sa.Column('units',sa.Integer(),nullable=False),
        sa.Column('direct',sa.Integer(),nullable=False),
        sa.Column('second',sa.Integer(),nullable=False),
        sa.Column('choice',sa.JSON(),nullable=True))

def downgrade():
    op.drop_table('contest_results')
    op.drop_table('contest_entries')
    op.drop_table('contest_state')
