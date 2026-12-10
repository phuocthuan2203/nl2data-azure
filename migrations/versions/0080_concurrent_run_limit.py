"""Persist the product-wide concurrent run limit.

Revision ID: 0080_concurrent_run_limit
"""
from alembic import op
import sqlalchemy as sa

revision = '0080_concurrent_run_limit'
down_revision = '0070_user_approval'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('product_admin_settings', sa.Column('concurrent_run_limit', sa.Integer(), nullable=False, server_default='5'))
    op.create_check_constraint('ck_product_concurrent_run_limit', 'product_admin_settings', 'concurrent_run_limit BETWEEN 1 AND 5')


def downgrade():
    op.drop_constraint('ck_product_concurrent_run_limit', 'product_admin_settings', type_='check')
    op.drop_column('product_admin_settings', 'concurrent_run_limit')
