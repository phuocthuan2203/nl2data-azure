"""Synthetic contract tests for usage and non-overlapping lifecycle durations."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from app.application.measurement import summarize_durations, summarize_usage
from app.contracts.models import RunStatus, TraceSpan, Usage


def span(run, operation, started, **attrs):
    return TraceSpan(span_id=uuid4(), run_id=run, operation=operation, component="fixture",
                     status="success", started_at=started, ended_at=started, attributes=attrs)


def test_multiple_turns_measure_disjoint_status_intervals():
    run, start = uuid4(), datetime(2026, 1, 1, tzinfo=UTC)
    states = [("QUEUED", 0), ("PROCESSING", 2), ("WAITING", 5), ("QUEUED", 15),
              ("PROCESSING", 16), ("WAITING", 20), ("QUEUED", 40),
              ("PROCESSING", 42), ("COMPLETED", 50)]
    markers = [span(run, "run.transition", start + timedelta(seconds=t), state=s)
               for s, t in states]
    nested = span(run, "model.invoke", start + timedelta(seconds=3), kind="chat")
    end = start + timedelta(seconds=50)
    record = SimpleNamespace(created_at=start, completed_at=end, status=RunStatus.COMPLETED)
    durations = summarize_durations(record, [nested, *markers], end)
    assert durations.complete
    assert durations.processing_seconds == 15
    assert durations.clarification_wait_seconds == 30
    assert durations.queue_wait_seconds == 5
    assert sum((durations.processing_seconds, durations.clarification_wait_seconds,
                durations.queue_wait_seconds)) == 50
    assert not summarize_durations(record, markers[1:], end).complete
    assert not summarize_durations(record, markers[:-1], end).complete
    assert not summarize_durations(record, [], end).complete


def test_usage_attempts_retries_unknowns_and_price():
    run, now = uuid4(), datetime.now(UTC)
    chat = span(run, "model.invoke", now, kind="chat")
    embedding = span(run, "model.invoke", now, kind="embedding")
    nested = span(run, "outer", now)
    def usage(model_span, status, **kwargs):
        return Usage(invocation_id=uuid4(), run_id=run, span_id=model_span.span_id,
                     model="fixture", deployment="fixture", status=status, **kwargs)
    attempts = [usage(chat, "success", input_tokens=12, output_tokens=3, cached_tokens=2,
                      estimated_cost=Decimal("0.25"), pricing_version="synthetic-v1"),
                usage(embedding, "error", embedding_input_items=3),
                usage(embedding, "success", embedding_input_items=3, input_tokens=7)]
    summary = summarize_usage([chat, embedding, nested], attempts)
    assert (summary.chat_invocations, summary.chat_attempts) == (1, 1)
    assert (summary.embedding_invocations, summary.embedding_attempts) == (1, 2)
    assert (summary.failed_attempts, summary.retries) == (1, 1)
    assert (summary.embedding_attempted_items, summary.embedding_successful_items) == (6, 3)
    assert summary.input_tokens is None and summary.unknown_input_token_attempts == 1
    assert summary.output_tokens is None and summary.known_output_tokens == 3
    assert summary.cached_tokens is None and summary.known_input_tokens == 19
    assert summary.estimated_cost is None and summary.pricing_versions == ("synthetic-v1",)
    old = attempts[-1].model_dump(exclude={"embedding_input_items"})
    attempts[-1] = Usage.model_validate(old)
    summary = summarize_usage([chat, embedding], attempts)
    assert summary.embedding_attempted_items is None
    assert summary.unknown_embedding_item_attempts == 1


def test_missing_or_unclassified_attempts_do_not_imply_complete_usage():
    run, now = uuid4(), datetime.now(UTC)
    chat = span(run, "model.invoke", now, kind="chat")
    summary = summarize_usage([chat], [])
    assert summary.incomplete_invocations == 1 and summary.input_tokens is None
    other = span(run, "unknown", now)
    item = Usage(invocation_id=uuid4(), run_id=run, span_id=other.span_id,
                 model="m", deployment="d", status="error")
    summary = summarize_usage([other], [item])
    assert summary.unknown_kind_attempts == 1 and summary.output_tokens is None


def test_complete_usage_and_synthetic_cost_total():
    run, now = uuid4(), datetime.now(UTC)
    model = span(run, "model.invoke", now, kind="chat")
    item = Usage(invocation_id=uuid4(), run_id=run, span_id=model.span_id,
                 model="fixture", deployment="fixture", status="success", input_tokens=10,
                 output_tokens=2, cached_tokens=1, estimated_cost=Decimal("0.002"),
                 pricing_version="synthetic-v1")
    summary = summarize_usage([model], [item])
    assert (summary.chat_invocations, summary.chat_attempts, summary.retries) == (1, 1, 0)
    assert (summary.input_tokens, summary.output_tokens, summary.cached_tokens) == (10, 2, 1)
    assert summary.estimated_cost == Decimal("0.002")
    assert summary.pricing_versions == ("synthetic-v1",) and summary.unknown_cost_attempts == 0
