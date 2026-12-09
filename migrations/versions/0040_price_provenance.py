"""Preserve pricing verification and model provenance.

Revision ID: 0040_price_provenance
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0040_price_provenance'
down_revision = '0030_admin'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('product_model_prices', sa.Column('pricing_set', sa.String()))
    op.add_column('product_model_prices', sa.Column('model_version', sa.String()))
    op.add_column('product_model_prices', sa.Column('verification_status', sa.String()))
    op.add_column('product_model_prices', sa.Column('verified_on', sa.String()))
    op.add_column('product_model_prices', sa.Column('reference_region', sa.String()))
    op.add_column('product_model_prices', sa.Column('meter_ids', JSONB))
    op.add_column('product_model_prices', sa.Column('verification_note', sa.Text()))


def downgrade():
    for name in ('verification_note', 'meter_ids', 'reference_region', 'verified_on', 'verification_status',
                 'model_version', 'pricing_set'):
        op.drop_column('product_model_prices', name)
