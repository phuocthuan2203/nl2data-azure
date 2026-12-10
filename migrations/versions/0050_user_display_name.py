"""Persist the verified provider display name.

Revision ID: 0050_user_display_name
"""
from alembic import op
import sqlalchemy as sa

revision = '0050_user_display_name'
down_revision = '0040_price_provenance'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('product_users', sa.Column('display_name', sa.String(200)))
    op.add_column('product_users', sa.Column('initial_credit_grant', sa.Integer()))


def downgrade():
    op.drop_column('product_users', 'initial_credit_grant')
    op.drop_column('product_users', 'display_name')
