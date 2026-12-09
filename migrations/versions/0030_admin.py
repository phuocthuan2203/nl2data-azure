"""Add T4 configuration and versioned prices.

Revision ID: 0030_admin
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0030_admin"
down_revision = "0003_product_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("product_admin_settings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("initial_credits", sa.Integer, nullable=False),
        sa.Column("enabled_engines", JSONB, nullable=False),
        sa.CheckConstraint("id = 1"), sa.CheckConstraint("initial_credits >= 0"))
    op.create_table("product_model_prices",
        sa.Column("version", sa.String, primary_key=True),
        sa.Column("provider", sa.String, nullable=False),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("deployment", sa.String, nullable=False),
        sa.Column("category", sa.String, nullable=False),
        sa.Column("currency", sa.String, nullable=False),
        sa.Column("billing_unit_tokens", sa.Integer, nullable=False),
        sa.Column("input_rate", sa.Numeric(30, 12), nullable=False),
        sa.Column("output_rate", sa.Numeric(30, 12)),
        sa.Column("cached_input_rate", sa.Numeric(30, 12)),
        sa.Column("source", sa.String, nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("region", sa.String),
        sa.Column("deployment_type", sa.String),
        sa.UniqueConstraint("provider", "model", "deployment", "category", "effective_at"),
        sa.CheckConstraint("category IN ('chat', 'embedding')"),
        sa.CheckConstraint("currency = 'USD'"),
        sa.CheckConstraint("billing_unit_tokens > 0"),
        sa.CheckConstraint("input_rate >= 0 AND (output_rate IS NULL OR output_rate >= 0) AND (cached_input_rate IS NULL OR cached_input_rate >= 0)"))


def downgrade():
    op.drop_table("product_model_prices")
    op.drop_table("product_admin_settings")
