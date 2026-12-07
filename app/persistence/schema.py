"""Application database schema; the Financial database is separate."""

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from datetime import datetime
from uuid import UUID as PyUUID


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "runs"
    run_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False, index=True)
    context: Mapped[dict] = mapped_column(JSONB, nullable=False)
    initial_action: Mapped[str | None] = mapped_column(String)
    terminal_action: Mapped[str | None] = mapped_column(String)
    outcome_reason: Mapped[str | None] = mapped_column(Text)
    response: Mapped[dict | None] = mapped_column(JSONB)
    result_reference: Mapped[PyUUID | None] = mapped_column(UUID(as_uuid=True))
    error: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(Base):
    __tablename__ = "messages"
    message_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    run_id: Mapped[PyUUID] = mapped_column(ForeignKey("runs.run_id"), nullable=False, index=True)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)


class Span(Base):
    __tablename__ = "trace_spans"
    span_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    run_id: Mapped[PyUUID] = mapped_column(ForeignKey("runs.run_id"), nullable=False, index=True)
    parent_span_id: Mapped[PyUUID | None] = mapped_column(UUID(as_uuid=True))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        UniqueConstraint("run_id", "span_id"),
        ForeignKeyConstraint(
            ["run_id", "parent_span_id"], ["trace_spans.run_id", "trace_spans.span_id"]
        ),
    )


class Result(Base):
    __tablename__ = "query_results"
    result_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    run_id: Mapped[PyUUID] = mapped_column(ForeignKey("runs.run_id"), nullable=False, index=True)
    span_id: Mapped[PyUUID | None] = mapped_column(UUID(as_uuid=True))
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["run_id", "span_id"], ["trace_spans.run_id", "trace_spans.span_id"]),
    )


class UsageRow(Base):
    __tablename__ = "llm_usage"
    invocation_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    run_id: Mapped[PyUUID] = mapped_column(ForeignKey("runs.run_id"), nullable=False, index=True)
    span_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    __table_args__ = (
        ForeignKeyConstraint(["run_id", "span_id"], ["trace_spans.run_id", "trace_spans.span_id"]),
    )
