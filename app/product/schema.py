"""Product tables, separate from the frozen research run schema."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.persistence.schema import Base


class User(Base):
    __tablename__ = "product_users"
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    provider: Mapped[str] = mapped_column(String, nullable=False)
    subject: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str | None] = mapped_column(String)
    display_name: Mapped[str | None] = mapped_column(String(200))
    initial_credit_grant: Mapped[int | None] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    credits: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        UniqueConstraint("provider", "subject", name="uq_product_identity"),
        CheckConstraint("provider = 'google'", name="ck_product_provider"),
        CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_product_role"),
        CheckConstraint("status IN ('PENDING', 'ACTIVE', 'DISABLED', 'REMOVED')", name="ck_product_status"),
        CheckConstraint("credits >= 0", name="ck_product_credits"),
    )


class Admission(Base):
    __tablename__ = "product_admissions"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("product_users.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("runs.run_id"), nullable=False, unique=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Settings(Base):
    __tablename__ = "product_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admission_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bootstrap_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("product_users.id"))
    __table_args__ = (CheckConstraint("id = 1", name="ck_product_settings_singleton"),)


class AuditEvent(Base):
    __tablename__ = "product_audit_events"
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("product_users.id"), nullable=False)
    subject_id: Mapped[UUID | None] = mapped_column(ForeignKey("product_users.id"))
    action: Mapped[str] = mapped_column(String, nullable=False)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
