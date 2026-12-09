from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.contracts.models import TraceSpan, Usage
from app.product.admin.cost import Price, aggregate_estimates, estimate_run

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def price(kind, model, **overrides):
    fields = dict(provider="azure", model=model, deployment=model, category=kind,
                  currency="USD", billing_unit_tokens=1000, input_rate=Decimal("2"),
                  output_rate=Decimal("4") if kind == "chat" else None,
                  cached_input_rate=Decimal("1") if kind == "chat" else None,
                  source="synthetic", version="fixture-1", effective_at=NOW)
    fields.update(overrides)
    return Price(**fields)


def evidence(run, kind, model, **kwargs):
    span = TraceSpan(span_id=uuid4(), run_id=run, operation="model.invoke", component="llm",
                     status="success", started_at=NOW, attributes={"kind": kind})
    usage = Usage(invocation_id=uuid4(), run_id=run, span_id=span.span_id, model=model,
                  deployment=model, status="success", **kwargs)
    return span, usage


def test_cost_includes_retry_and_lifecycle_segments_and_reconciles():
    run = uuid4()
    a, first = evidence(run, "chat", "chat", input_tokens=100, cached_tokens=20, output_tokens=10)
    retry = first.model_copy(update={"invocation_id": uuid4(), "status": "error"})
    b, clarification = evidence(run, "chat", "chat", input_tokens=50, cached_tokens=0, output_tokens=5)
    c, embedding = evidence(run, "embedding", "embed", input_tokens=100, cached_tokens=None)
    prices = [price("chat", "chat"), price("embedding", "embed")]
    result = estimate_run(run, [a, b, c], [first, retry, clarification, embedding, first],
                          prices, evidence_complete=True)
    assert result.completeness == "complete"
    assert result.chat_usd == Decimal("0.56")
    assert result.embedding_usd == Decimal("0.2")
    assert result.known_subtotal_usd == Decimal("0.76")
    assert set(result.provenance) == set(prices)
    total = aggregate_estimates([result, result])
    assert total.known_subtotal_usd == Decimal("1.52")
    assert total.chat_usd + total.embedding_usd == total.known_subtotal_usd


def test_missing_evidence_and_zero_are_distinct():
    run = uuid4()
    span, usage = evidence(run, "chat", "chat", input_tokens=0, cached_tokens=0, output_tokens=0)
    p = price("chat", "chat")
    zero = estimate_run(run, [span], [usage], [p], evidence_complete=True)
    missing = estimate_run(run, [], [], [p], evidence_complete=True)
    partial = estimate_run(run, [span], [usage], [p], evidence_complete=False)
    assert zero.completeness == "complete" and zero.known_subtotal_usd == 0
    assert missing.completeness == "unknown" and missing.known_subtotal_usd is None
    assert partial.completeness == "partial" and partial.known_subtotal_usd == 0
    assert aggregate_estimates([zero, missing]).completeness == "partial"


def test_missing_cached_usage_price_and_conflicting_duplicate():
    run = uuid4()
    span, usage = evidence(run, "chat", "chat", input_tokens=10, output_tokens=2)
    assert estimate_run(run, [span], [usage], [price("chat", "chat")],
                        evidence_complete=True).completeness == "unknown"
    assert estimate_run(run, [span], [usage], [], evidence_complete=True).completeness == "unknown"
    with pytest.raises(ValueError):
        estimate_run(run, [span], [usage, usage.model_copy(update={"input_tokens": 11})], [],
                     evidence_complete=True)
