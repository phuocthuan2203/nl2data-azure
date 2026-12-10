"""Require explicit approval for existing ordinary users.

Revision ID: 0070_user_approval
"""
from alembic import op

revision = '0070_user_approval'
down_revision = '0060_admission_limit'
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint('ck_product_status', 'product_users', type_='check')
    op.create_check_constraint('ck_product_status', 'product_users',
                               "status IN ('PENDING', 'ACTIVE', 'DISABLED', 'REMOVED')")
    op.execute("UPDATE product_users SET status = 'PENDING' WHERE role = 'USER' AND status = 'ACTIVE'")


def downgrade():
    # Rollback must not silently approve users who are awaiting approval.
    op.execute("UPDATE product_users SET status = 'DISABLED' WHERE status = 'PENDING'")
    op.drop_constraint('ck_product_status', 'product_users', type_='check')
    op.create_check_constraint('ck_product_status', 'product_users',
                               "status IN ('ACTIVE', 'DISABLED', 'REMOVED')")
