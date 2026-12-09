"""Create product foundation tables.

Revision ID: 0003_product_foundation
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_product_foundation"
down_revision = "0002_result_reference"
branch_labels = None
depends_on = None


def upgrade():
    uuid = postgresql.UUID(as_uuid=True)
    op.create_table("product_users",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("email", sa.String()),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "subject", name="uq_product_identity"),
        sa.CheckConstraint("provider = 'google'", name="ck_product_provider"),
        sa.CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_product_role"),
        sa.CheckConstraint("status IN ('ACTIVE', 'DISABLED', 'REMOVED')", name="ck_product_status"),
        sa.CheckConstraint("credits >= 0", name="ck_product_credits"))
    op.create_table("product_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("admission_enabled", sa.Boolean(), nullable=False),
        sa.Column("bootstrap_user_id", uuid, sa.ForeignKey("product_users.id")),
        sa.CheckConstraint("id = 1", name="ck_product_settings_singleton"))
    op.create_table("product_admissions",
        sa.Column("user_id", uuid, sa.ForeignKey("product_users.id"), primary_key=True),
        sa.Column("key", sa.String(128), primary_key=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("run_id", uuid, sa.ForeignKey("runs.run_id"), nullable=False, unique=True))
    op.create_table("product_audit_events",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("actor_id", uuid, sa.ForeignKey("product_users.id"), nullable=False),
        sa.Column("subject_id", uuid, sa.ForeignKey("product_users.id")),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    for table in ("product_audit_events", "product_admissions", "product_settings", "product_users"):
        op.drop_table(table)
