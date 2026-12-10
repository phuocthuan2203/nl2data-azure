"""T4-owned configuration and append-only pricing records."""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.schema import Base


class AdminSettings(Base):
    __tablename__ = "product_admin_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    initial_credits: Mapped[int] = mapped_column(Integer, nullable=False)
    enabled_engines: Mapped[list] = mapped_column(JSONB, nullable=False)
    admission_limit: Mapped[int] = mapped_column(Integer, nullable=False, server_default="300")
    concurrent_run_limit: Mapped[int] = mapped_column(Integer, nullable=False, server_default="5")
    __table_args__ = (CheckConstraint("id = 1"), CheckConstraint("initial_credits >= 0"),
                      CheckConstraint("concurrent_run_limit BETWEEN 1 AND 5", name="ck_product_concurrent_run_limit"))


class PriceRecord(Base):
    __tablename__ = "product_model_prices"
    version: Mapped[str] = mapped_column(String, primary_key=True)
    provider: Mapped[str] = mapped_column(String, nullable=False)
    model: Mapped[str] = mapped_column(String, nullable=False)
    deployment: Mapped[str] = mapped_column(String, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)
    currency: Mapped[str] = mapped_column(String, nullable=False)
    billing_unit_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    input_rate: Mapped[Decimal] = mapped_column(Numeric(30, 12), nullable=False)
    output_rate: Mapped[Decimal | None] = mapped_column(Numeric(30, 12))
    cached_input_rate: Mapped[Decimal | None] = mapped_column(Numeric(30, 12))
    source: Mapped[str] = mapped_column(String, nullable=False)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pricing_set: Mapped[str | None] = mapped_column(String)
    model_version: Mapped[str | None] = mapped_column(String)
    verification_status: Mapped[str | None] = mapped_column(String)
    verified_on: Mapped[str | None] = mapped_column(String)
    reference_region: Mapped[str | None] = mapped_column(String)
    meter_ids: Mapped[list | None] = mapped_column(JSONB)
    verification_note: Mapped[str | None] = mapped_column(Text)
    region: Mapped[str | None] = mapped_column(String)
    deployment_type: Mapped[str | None] = mapped_column(String)
    __table_args__ = (UniqueConstraint("provider", "model", "deployment", "category", "effective_at"),
                      CheckConstraint("category IN ('chat', 'embedding')"),
                      CheckConstraint("currency = 'USD'"),
                      CheckConstraint("billing_unit_tokens > 0"),
                      CheckConstraint("input_rate >= 0 AND (output_rate IS NULL OR output_rate >= 0) AND (cached_input_rate IS NULL OR cached_input_rate >= 0)"))
