"""Persist the selected result returned by an engine.

Revision ID: 0002_result_reference
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_result_reference"
down_revision = "0001_application"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("runs", sa.Column("result_reference", postgresql.UUID(as_uuid=True)))


def downgrade():
    op.drop_column("runs", "result_reference")
