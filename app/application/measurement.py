"""Summarize durable measurement evidence without inventing missing values."""

from collections import Counter
from datetime import datetime
from uuid import uuid4

from app.contracts.models import DurationSummary, RunStatus, TraceSpan, UsageSummary
from app.persistence.schema import Span


def transition(session, run_id, state, when, *, interrupted=False):
    record = TraceSpan(span_id=uuid4(), run_id=run_id, operation="run.transition",
                       component="run_manager", status="success", started_at=when,
                       ended_at=when, attributes={"state": state.value,
                                                  "interrupted": interrupted})
    session.add(Span(span_id=record.span_id, run_id=run_id, parent_span_id=None,
                     data=record.model_dump(mode="json")))


def summarize_durations(record, spans, end: datetime):
    markers = sorted((s for s in spans if s.operation == "run.transition"),
                     key=lambda s: s.started_at)
    unknown = DurationSummary()
    if not markers or markers[0].started_at != record.created_at:
        return unknown
    states = [s.attributes.get("state") for s in markers]
    valid_next = {"QUEUED": {"PROCESSING"}, "PROCESSING": {"WAITING", "COMPLETED", "FAILED"},
                  "WAITING": {"QUEUED", "FAILED"}}
    if (states[0] != "QUEUED" or states[-1] != record.status.value
            or any(s.attributes.get("interrupted") for s in markers)
            or any(b not in valid_next.get(a, set()) for a, b in zip(states, states[1:]))
            or markers[-1].started_at > end):
        return unknown
    if record.status in (RunStatus.COMPLETED, RunStatus.FAILED):
        if record.completed_at != markers[-1].started_at:
            return unknown
    totals = {"QUEUED": 0.0, "PROCESSING": 0.0, "WAITING": 0.0}
    points = [s.started_at for s in markers] + [end]
    for state, start, stop in zip(states, points, points[1:]):
        if stop < start:
            return unknown
        if state in totals:
            totals[state] += (stop - start).total_seconds()
        elif stop != start:
            return unknown
    return DurationSummary(processing_seconds=totals["PROCESSING"],
                           clarification_wait_seconds=totals["WAITING"],
                           queue_wait_seconds=totals["QUEUED"], complete=True)


def summarize_usage(spans, usages):
    models = {span.span_id: span for span in spans if span.operation == "model.invoke"}
    counts = Counter(u.span_id for u in usages)
    unknown_kinds = sum(1 for u in usages if u.span_id not in models
                        or models[u.span_id].attributes.get("kind") not in ("chat", "embedding"))
    incomplete = sum(span.status != "success" or not counts[span.span_id]
                     for span in models.values())
    chat = [u for u in usages if u.span_id in models
            and models[u.span_id].attributes.get("kind") == "chat"]
    embedding = [u for u in usages if u.span_id in models
                 and models[u.span_id].attributes.get("kind") == "embedding"]
    uncertain = bool(unknown_kinds or incomplete or any(
        u.status not in ("success", "error") for u in usages))

    def total(rows, field, uncertain_extra=False):
        values = [getattr(u, field) for u in rows]
        if uncertain or uncertain_extra or any(v is None for v in values):
            return None
        return sum(values)

    versions = sorted({u.pricing_version for u in usages if u.pricing_version is not None})
    return UsageSummary(
        chat_invocations=sum(s.attributes.get("kind") == "chat" for s in models.values()),
        chat_attempts=len(chat),
        embedding_invocations=sum(s.attributes.get("kind") == "embedding" for s in models.values()),
        embedding_attempts=len(embedding),
        failed_attempts=sum(u.status == "error" for u in usages),
        retries=sum(max(0, count - 1) for count in counts.values()),
        unknown_kind_attempts=unknown_kinds,
        unknown_kind_invocations=sum(s.attributes.get("kind") not in ("chat", "embedding")
                                     for s in models.values()),
        unknown_status_attempts=sum(u.status not in ("success", "error") for u in usages),
        incomplete_invocations=incomplete,
        embedding_attempted_items=total(embedding, "embedding_input_items"),
        embedding_successful_items=total([u for u in embedding if u.status == "success"],
                                         "embedding_input_items"),
        input_tokens=total(usages, "input_tokens"),
        output_tokens=total(chat, "output_tokens"),
        cached_tokens=total(usages, "cached_tokens"),
        known_input_tokens=sum(u.input_tokens for u in usages if u.input_tokens is not None),
        known_output_tokens=sum(u.output_tokens for u in chat if u.output_tokens is not None),
        known_cached_tokens=sum(u.cached_tokens for u in usages if u.cached_tokens is not None),
        known_embedding_attempted_items=sum(u.embedding_input_items for u in embedding
                                            if u.embedding_input_items is not None),
        unknown_cost_attempts=sum(u.estimated_cost is None or u.pricing_version is None
                                  for u in usages),
        unknown_input_token_attempts=sum(u.input_tokens is None for u in usages),
        unknown_output_token_attempts=sum(u.output_tokens is None for u in chat) + unknown_kinds,
        unknown_cached_token_attempts=sum(u.cached_tokens is None for u in usages),
        unknown_embedding_item_attempts=sum(u.embedding_input_items is None for u in embedding),
        estimated_cost=(total(usages, "estimated_cost", any(u.pricing_version is None for u in usages))
                        if usages else None),
        pricing_versions=tuple(versions),
    )
