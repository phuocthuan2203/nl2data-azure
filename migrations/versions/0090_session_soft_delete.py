"""Record owner-side deletion without removing execution records.

Revision ID: 0090_session_soft_delete
"""
from alembic import op
import sqlalchemy as sa

revision = '0090_session_soft_delete'
down_revision = '0080_concurrent_run_limit'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('product_admissions', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    # A prior binary cannot enforce existing soft-delete markers.
    op.execute("LOCK TABLE product_admissions IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM product_admissions WHERE deleted_at IS NOT NULL) THEN
            RAISE EXCEPTION 'Cannot remove session deletion markers while deleted sessions exist';
        END IF;
    END $$""")
    op.drop_column('product_admissions', 'deleted_at')
