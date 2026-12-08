"""Run-scoped monotonic deadline inherited by async integration calls."""

from contextvars import ContextVar

run_deadline: ContextVar[float | None] = ContextVar("run_deadline", default=None)
