import asyncio
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.contracts.models import (
    Action, Column, EngineResult, ErrorInfo, ExecutionProfile, ExecutionStatus,
    Interaction, QueryResult, ResponseContent, ResultRecord, RunContext, RunStatus,
    SqlOutcome, Usage,
)
from app.contracts.ports import Engine
from app.contracts.typed_values import decode_value, encode_value


def profile():
    return ExecutionProfile(
        name="evaluation", version="1", model="model", max_clarification_turns=1,
        max_correction_attempts=2, sql_timeout_seconds=30, processing_timeout_seconds=120,
        knowledge_version="k1", data_version="d1", prompt_version="p1",
    )


def test_typed_result_round_trip_preserves_types_and_duplicates():
    values = [Decimal("10.2300"), date(2024, 2, 29),
              datetime(2024, 1, 2, 3, 4, tzinfo=timezone.utc), None,
              [1, {"amount": Decimal("0.10")}], True, 12345678901234567890, "10.2300"]
    row = tuple(encode_value(v) for v in values)
    result = QueryResult(columns=tuple(Column(name=str(i), database_type="test")
                                       for i in range(len(row))),
                         rows=(row, row), row_count=2, is_complete=True)
    restored = QueryResult.model_validate_json(result.model_dump_json())
    decoded = [decode_value(v) for v in restored.rows[0]]
    assert decoded == values
    assert type(decoded[0]) is Decimal and decoded[0].as_tuple() == values[0].as_tuple()
    assert type(decoded[1]) is date and type(decoded[2]) is datetime
    assert type(decoded[4][1]["amount"]) is Decimal
    assert restored.rows[0] == restored.rows[1]


def test_incomplete_result_and_failure_keep_nulls():
    result = QueryResult(columns=(Column(name="x", database_type="int"),),
                         rows=((encode_value(None),),), row_count=1, is_complete=False)
    outcome = SqlOutcome(status=ExecutionStatus.RESOURCE_LIMIT, result=result,
                         error=ErrorInfo(code="limit", message="incomplete", stage="sql"))
    restored = SqlOutcome.model_validate_json(outcome.model_dump_json())
    assert not restored.result.is_complete
    assert decode_value(restored.result.rows[0][0]) is None
    failure = EngineResult(run_id=uuid4(), status=RunStatus.FAILED, outcome_reason="technical",
                           error=ErrorInfo(code="timeout", message="failed", stage="model"))
    restored_failure = EngineResult.model_validate_json(failure.model_dump_json())
    assert restored_failure.action is None and restored_failure.result_reference is None
    usage = Usage(invocation_id=uuid4(), run_id=uuid4(), span_id=uuid4(), model="m",
                  deployment="d", status="error")
    assert Usage.model_validate_json(usage.model_dump_json()).input_tokens is None
    assert usage.estimated_cost is None


def test_engine_start_resume_same_context_contract():
    class FakeEngine:
        async def start(self, context: RunContext) -> EngineResult:
            return EngineResult(run_id=context.run_id, status=RunStatus.WAITING,
                                action=Action.CLARIFY, response=ResponseContent(message="Which year?"))

        async def resume(self, context: RunContext) -> EngineResult:
            assert context.original_question == "Revenue?"
            assert context.interactions[0].reply == "2024"
            return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                                action=Action.ANSWER, response=ResponseContent(message="Done"))

    engine: Engine = FakeEngine()
    context = RunContext(run_id=uuid4(), owner_id="owner", engine="baseline", target="financial",
                         original_question="Revenue?", profile=profile())
    first = asyncio.run(engine.start(context))
    resumed = RunContext.model_validate({**context.model_dump(), "interactions":
                                          [Interaction(clarification="Which year?", reply="2024")]})
    second = asyncio.run(engine.resume(RunContext.model_validate_json(resumed.model_dump_json())))
    assert first.run_id == second.run_id == context.run_id
    with pytest.raises(ValidationError):
        context.original_question = "changed"


def test_final_candidate_and_delivered_result_are_separate():
    record = ResultRecord(result_id=uuid4(), run_id=uuid4(), candidate_id=uuid4(), sql="SELECT 1",
                          outcome=SqlOutcome(status=ExecutionStatus.EXECUTION_ERROR),
                          is_final_candidate=True, is_selected=False, is_delivered=False)
    assert ResultRecord.model_validate_json(record.model_dump_json()) == record


def test_malformed_values_and_result_shapes_rejected():
    with pytest.raises(ValueError):
        decode_value({"type": "int", "value": "not-an-int"})
    with pytest.raises(ValueError):
        encode_value(float("nan"))
    with pytest.raises(ValidationError):
        QueryResult(columns=(Column(name="x", database_type="int"),),
                    rows=((encode_value(1),),), row_count=2, is_complete=True)
    with pytest.raises(ValidationError):
        QueryResult(columns=(Column(name="x", database_type="int"),),
                    rows=(({"type": "unknown", "value": "x"},),), row_count=1, is_complete=True)


def test_retrieval_api_evidence_and_persistence_round_trips():
    from app.contracts.models import (
        EvidenceView, KnowledgeItem, MessageRecord, ModelRequest, ModelResponse,
        Relationship, ResultView, RetrievalRequest, RetrievalResult, RunRecord, RunView,
        StartRequest, TraceEvent, TraceSpan,
    )

    run_id, span_id = uuid4(), uuid4()
    now = datetime.now(timezone.utc)
    context = RunContext(run_id=run_id, owner_id="owner", engine="proposed", target="financial",
                         original_question="Question", profile=profile())
    request = RetrievalRequest(question=context.original_question, history=context.interactions,
                               target=context.target, knowledge_version="k1", needs=("meaning",),
                               max_items=5, token_budget=4000)
    retrieval = RetrievalResult(items=(KnowledgeItem(
        knowledge_id="K001", content="Synthetic", rank=1, provenance="fixture",
        relationships=(Relationship(source_id="K001", relation="depends_on", target_id="K002"),),
    ),), queries=("Question",), limits_reached=("budget",))
    usage = Usage(invocation_id=uuid4(), run_id=run_id, span_id=span_id, model="m",
                  deployment="d", status="success", input_tokens=2)
    span = TraceSpan(span_id=span_id, run_id=run_id, operation="retrieve", component="fixture",
                     status="ok", started_at=now,
                     events=(TraceEvent(name="retrieved", occurred_at=now),))
    query_result = QueryResult(columns=(Column(name="n", database_type="numeric"),),
                               rows=((encode_value(Decimal("1.0")),),), row_count=1,
                               is_complete=True)
    instances = [request, retrieval, ModelRequest(run_id=run_id, prompt_id="p", prompt_version="1",
                 content="hello", output_schema={"type": "object"}),
                 ModelResponse(content="{}", usage=usage),
                 RunRecord(context=context, status=RunStatus.QUEUED, created_at=now),
                 MessageRecord(message_id=uuid4(), run_id=run_id, role="user", content="hi",
                               created_at=now),
                 StartRequest(engine="proposed", target="financial", question="Question",
                              profile="evaluation"),
                 RunView(run_id=run_id, owner_id="owner", status=RunStatus.QUEUED),
                 EvidenceView(run_id=run_id, owner_id="owner", spans=(span,), usage=(usage,)),
                 ResultView(run_id=run_id, owner_id="owner", result_id=uuid4(),
                            result=query_result)]
    for item in instances:
        assert type(item).model_validate_json(item.model_dump_json()) == item
