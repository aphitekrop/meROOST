"""Private inbox entries for administrative cosmetic gifts."""
from alembic import op
import sqlalchemy as sa
revision='0048'
down_revision='0047'
branch_labels=None
depends_on=None

def upgrade():
    op.add_column('notifications',sa.Column('gift_payload',sa.JSON(),nullable=True))

def downgrade():
    op.drop_column('notifications','gift_payload')
