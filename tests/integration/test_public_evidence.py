"""Public evidence must exclude internal model content, even if trace capture is enabled."""
from datetime import UTC, datetime
from uuid import uuid4

from app.application.public_evidence import public_span, public_usage
from app.contracts.models import ErrorInfo, TraceEvent, TraceSpan, Usage


def test_public_projection_does_not_expose_internal_reasoning_or_provider_details():
    now = datetime.now(UTC)
    run_id, span_id = uuid4(), uuid4()
    span = TraceSpan(span_id=span_id, run_id=run_id, operation="proposed.workflow", component="llm",
        status="error", started_at=now, attributes={"prompt_version": "v1", "private": "internal-marker"},
        error=ErrorInfo(code="failure", stage="workflow", message="internal-marker"), events=(
            TraceEvent(name="request", occurred_at=now, payload={"body": "internal-marker"}),
            TraceEvent(name="response", occurred_at=now, payload={"body": "internal-marker"}),
            TraceEvent(name="validation", occurred_at=now, payload={"candidate_id": "candidate",
                "assessment": {"verdict": "REVISE", "reason": "internal-marker", "evidence": "internal-marker"}}),
            TraceEvent(name="correction", occurred_at=now, payload={"attempt": 1, "source": "validator",
                "feedback": {"instruction": "internal-marker"}}),
        ))
    projected = public_span(span)
    assert "internal-marker" not in projected.model_dump_json()
    assert projected.attributes == {"prompt_version": "v1"}
    assert [event.name for event in projected.events] == ["validation", "correction"]
    assert projected.events[0].payload["assessment"] == {"verdict": "REVISE"}
    usage = Usage(invocation_id=uuid4(), run_id=run_id, span_id=span_id, model="model",
                  deployment="deployment", status="error", error=span.error)
    assert "internal-marker" not in public_usage(usage).model_dump_json()


def test_cosmos_configuration_requires_factory_and_hybrid_search(monkeypatch):
    import pytest
    from app.main import create_app

    monkeypatch.setenv("NL2DATA_GRAPH_MODE", "cosmos")
    monkeypatch.setenv("NL2DATA_SEARCH_MODE", "hybrid")
    monkeypatch.delenv("NL2DATA_GREMLIN_CLIENT_FACTORY", raising=False)
    with pytest.raises(ValueError, match="CLIENT_FACTORY"):
        create_app()
    monkeypatch.setenv("NL2DATA_SEARCH_MODE", "schema-only")
    with pytest.raises(ValueError, match="hybrid Search"):
        create_app()


def test_legacy_profile_snapshot_can_resume():
    import asyncio
    import json
    from app.contracts.models import ExecutionProfile, Interaction, RunContext
    from app.engines.proposed.engine import ProposedEngine
    from app.engines.proposed.models import ExecutionBoard

    profile = ExecutionProfile(name="legacy", version="1", model="fixture", max_clarification_turns=1,
        max_correction_attempts=2, sql_timeout_seconds=1, processing_timeout_seconds=2,
        knowledge_version="v1", data_version="v1", prompt_version="v1")
    run_id = uuid4()
    old_profile = profile.model_dump(mode="json", exclude={"runtime"})
    board = ExecutionBoard(run_id=run_id, original_question="question", stage="clarify")
    state = {"version": 1, "owner_id": "owner", "target": "financial", "profile": old_profile,
             "board": board.model_dump(mode="json")}
    context = RunContext(run_id=run_id, owner_id="owner", engine="proposed", target="financial",
        original_question="question", profile=profile, engine_state_json=json.dumps(state),
        interactions=(Interaction(clarification="which?", reply="this"),))
    engine = ProposedEngine(store=None, model_factory=None, retriever_factory=None,
                            executor=None, schema_by_target={})
    assert asyncio.run(engine._previous_board(context)).stage == "clarify"
