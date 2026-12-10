"""Add a lifetime product admission limit."""
from alembic import op
import sqlalchemy as sa

revision = '0060_admission_limit'
down_revision = '0050_user_display_name'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('product_admin_settings', sa.Column('admission_limit', sa.Integer(), nullable=False, server_default='300'))
    op.create_check_constraint('ck_product_admission_limit', 'product_admin_settings', 'admission_limit >= 300')


def downgrade():
    op.drop_constraint('ck_product_admission_limit', 'product_admin_settings', type_='check')
    op.drop_column('product_admin_settings', 'admission_limit')
