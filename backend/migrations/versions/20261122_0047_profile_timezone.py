"""Private profile timezone and immutable local publication clock."""
from alembic import op
import sqlalchemy as sa
revision='0047'
down_revision='0046'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('users',sa.Column('profile_timezone',sa.String(64),nullable=True))
    op.add_column('posts',sa.Column('local_hour',sa.Integer(),nullable=True))
    op.add_column('posts',sa.Column('local_weekday',sa.Integer(),nullable=True))

def downgrade():
    op.drop_column('posts','local_weekday')
    op.drop_column('posts','local_hour')
    op.drop_column('users','profile_timezone')
