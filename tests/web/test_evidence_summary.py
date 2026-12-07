"""Render the public evidence page with synthetic measurement records."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.measurement import summarize_usage
from app.contracts.models import DurationSummary, EvidenceView, TraceEvent, TraceSpan, Usage
from app.web.routes import web_router


def render(mode):
    run, now = uuid4(), datetime(2026, 1, 1, tzinfo=UTC)
    def span(kind, status="success", operation="model.invoke"):
        return TraceSpan(span_id=uuid4(), run_id=run, operation=operation, component="fixture",
                         status=status, started_at=now, ended_at=now + timedelta(seconds=1),
                         attributes={"kind": kind})
    chat, embedding = span("chat"), span("embedding")
    def usage(s, **kw):
        return Usage(invocation_id=uuid4(), run_id=run, span_id=s.span_id,
                     model="fixture", deployment="fixture", status=kw.pop("status", "success"), **kw)
    items = [usage(chat, input_tokens=10, output_tokens=2, cached_tokens=0,
                   estimated_cost=Decimal("0.25"), pricing_version="synthetic")]
    spans = [chat]
    if mode == "partial":
        spans.append(embedding)
        items.extend([usage(embedding, status="error", embedding_input_items=3),
                      usage(embedding, embedding_input_items=3, input_tokens=7)])
    for i in range(2 if mode == "partial" else 0):
        s = span("sql", operation="sql.execute")
        s = s.model_copy(update={"attributes": {"candidate_id": f"candidate-{i}"},
            "events": (TraceEvent(name="sql_execution", occurred_at=now,
                                  payload={"status": "SUCCESS" if i else "TIMEOUT"}),)})
        spans.append(s)
    summary = None if mode == "historical" else summarize_usage(spans, items)
    durations = None if mode == "historical" else DurationSummary(
        processing_seconds=2, clarification_wait_seconds=4 if mode == "partial" else 0,
        queue_wait_seconds=0, complete=True)
    evidence = EvidenceView(run_id=run, owner_id="owner", spans=tuple(spans), usage=tuple(items),
                            usage_summary=summary, durations=durations, elapsed_seconds=6)
    class Manager:
        async def evidence(self, owner, run_id):
            return evidence
    async def owner():
        return "owner"
    app = FastAPI()
    app.include_router(web_router(Manager(), owner, engines=[], targets=[], profiles=[]))
    with TestClient(app) as client:
        response = client.get(f"/runs/{run}/evidence")
        assert response.status_code == 200
        return response.text


def test_complete_no_embedding_cost_and_zero():
    html = render("complete")
    assert "Chat invocations: 1; attempts: 1" in html
    assert "Embedding invocations: 0; attempts: 0; input items attempted: 0; successful: 0" in html
    assert "Cached input tokens (included in input): 0" in html
    assert "Estimated cost: 0.25 (estimate, not billed cost)" in html
    assert "Pricing version: synthetic" in html
    assert "Clarification waiting: 0.0 seconds" in html
    assert "Trace spans" in html and "fixture" in html


def test_partial_retry_waiting_and_multiple_sql_attempts():
    html = render("partial")
    assert "Embedding invocations: 1; attempts: 2; input items attempted: 6; successful: 3" in html
    assert "Failed attempts: 1; retries: 1" in html
    assert "Input tokens: unknown (17 recorded, partial)" in html
    assert "Output tokens: unknown (2 recorded, partial)" in html
    assert "Chat output tokens: 2" in html
    assert "Estimated cost: unknown" in html
    assert "Clarification waiting: 4.0 seconds" in html
    assert "candidate-0" in html and "TIMEOUT" in html and "candidate-1" in html and "SUCCESS" in html
    assert "1000.000 ms" in html and "may still be active or waiting" in html


def test_historical_evidence_unknown_and_detail_preserved():
    html = render("historical")
    assert "Usage summary: unknown" in html
    assert "Active processing: unknown" in html
    assert "No SQL execution spans recorded" in html
    assert "Usage and estimated cost details" in html and "Trace spans" in html
