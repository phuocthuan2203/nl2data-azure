"""Record durable evidence through the shared persistence boundary."""

from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.contracts.models import ErrorInfo, TraceEvent, TraceSpan, Usage


def now():
    return datetime.now(UTC)


class EvidencePersistenceError(RuntimeError):
    """Required evidence could not be persisted."""


class EvidenceRecorder:
    def __init__(self, persistence, run_id: UUID):
        self.persistence = persistence
        self.run_id = run_id

    async def save_span(self, span: TraceSpan):
        if span.run_id != self.run_id:
            raise ValueError("span belongs to another run")
        try:
            await self.persistence.save_span(span)
        except Exception as exc:
            raise EvidencePersistenceError("could not persist span") from exc

    async def save_usage(self, usage: Usage):
        if usage.run_id != self.run_id:
            raise ValueError("usage belongs to another run")
        try:
            await self.persistence.save_usage(usage)
        except Exception as exc:
            raise EvidencePersistenceError("could not persist usage") from exc

    @asynccontextmanager
    async def span(self, operation, *, parent_span_id=None, attributes=None):
        span = Span(self, operation, parent_span_id, attributes or {})
        await self.save_span(span.record())
        try:
            yield span
        except BaseException as exc:
            span.status = "error"
            code = ("timeout" if isinstance(exc, TimeoutError) else
                    "cancelled" if type(exc).__name__ == "CancelledError" else
                    "invalid_input" if isinstance(exc, ValueError) else "operation_failed")
            span.error = ErrorInfo(code=code, message="Operation failed", stage=operation)
            raise
        else:
            span.status = "success"
        finally:
            span.ended_at = now()
            await self.save_span(span.record())


class Span:
    def __init__(self, recorder, operation, parent_span_id, attributes):
        self.recorder, self.operation = recorder, operation
        self.span_id, self.parent_span_id = uuid4(), parent_span_id
        self.attributes, self.events = attributes, []
        self.started_at, self.ended_at = now(), None
        self.status, self.error = "running", None

    def event(self, name, payload):
        self.events.append(TraceEvent(name=name, occurred_at=now(), payload=payload))

    def record(self):
        component = ("sql" if self.operation.startswith("sql.") else
                     "retrieval" if "retrieval" in self.operation else
                     "llm" if self.operation == "model.invoke" else "engine")
        return TraceSpan(span_id=self.span_id, run_id=self.recorder.run_id,
                         parent_span_id=self.parent_span_id, operation=self.operation,
                         component=component, status=self.status, started_at=self.started_at,
                         ended_at=self.ended_at, attributes=self.attributes,
                         events=tuple(self.events), error=self.error)
