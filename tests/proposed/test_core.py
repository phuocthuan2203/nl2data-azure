"""Exercise the real MAF agent boundary and deterministic orchestration."""

import asyncio
import os
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.contracts.models import (
    ExecutionProfile, ExecutionStatus, KnowledgeItem, RunContext, SqlOutcome,
)
from app.contracts.typed_values import decode_value
from app.engines.proposed.agents import make_agents
from app.engines.proposed.fixtures import FixtureRetriever
from app.engines.proposed.models import IntentAssessment, Plan
from app.engines.proposed.orchestrator import ProposedOrchestrator
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.observability.recorder import EvidenceRecorder


class MemoryStore:
    def __init__(self):
        self.spans, self.results = {}, {}

    async def save_span(self, span):
        self.spans[span.span_id] = span

    async def save_result(self, record, *, span_id=None):
        self.results[record.result_id] = (record, span_id)


class Model:
    def __init__(self, decision="PROCEED", sql="SELECT sum(amount) FROM example"):
        self.decision, self.sql, self.requests = decision, sql, []

    async def invoke_typed(self, request, output_type):
        self.requests.append(request)
        if output_type is IntentAssessment:
            return IntentAssessment(decision=self.decision, intent="sum amounts",
                                    knowledge_needs=("amount meaning",), reason="test"), None
        return Plan(decision="PROCEED", sql=self.sql, reason="test"), None


def context():
    return RunContext(run_id=uuid4(), owner_id="owner", engine="proposed", target="financial",
        original_question="What is the total?", profile=ExecutionProfile(name="test", version="1",
        model="fixture", max_clarification_turns=2, max_correction_attempts=2,
        sql_timeout_seconds=3, processing_timeout_seconds=10, knowledge_version="test-v1",
        data_version="test", prompt_version="test"))


def fixture():
    return FixtureRetriever(target="financial", knowledge_version="test-v1", items=(
        KnowledgeItem(knowledge_id="K1", content="Amount is an integer", rank=1,
                      provenance="synthetic fixture"),))


class FailedExecutor:
    async def execute(self, request):
        return SqlOutcome(status=ExecutionStatus.EXECUTION_ERROR)


def run(executor, model=None, retriever=None, store=None):
    ctx = context()
    model, store = model or Model(), store or MemoryStore()
    interpreter, planner = make_agents(model, ctx.run_id)
    orchestrator = ProposedOrchestrator(interpreter, planner, retriever or fixture(), executor,
        EvidenceRecorder(store, ctx.run_id), store, "CREATE TABLE example (amount integer)")
    return asyncio.run(orchestrator.run(ctx)), model, store


def test_structured_outputs_and_decision_validation():
    with pytest.raises(ValidationError):
        Plan(decision="PROCEED", sql=None, reason="bad")
    with pytest.raises(ValidationError):
        IntentAssessment(decision="OTHER", intent="x", knowledge_needs=(), reason="x")


def test_evidence_failure_and_scoped_requests():
    board, model, store = run(FailedExecutor())
    assert board.stage == "execution_failed"
    assert board.original_question == "What is the total?"
    assert board.intent_assessment.knowledge_needs == ("amount meaning",)
    assert board.active_knowledge_context.items[0].knowledge_id == "K1"
    assert len(model.requests) == 2
    assert "Interpret the user's" in model.requests[0].content
    assert "CREATE TABLE" not in model.requests[0].content
    assert "CREATE TABLE" in model.requests[1].content
    assert "K1" in model.requests[1].content
    execution = board.execution_outcomes[0]
    record, span_id = store.results[execution.result_id]
    assert record.candidate_id == board.sql_candidates[0].candidate_id == execution.candidate_id
    assert not record.is_selected and not record.is_delivered
    assert span_id == board.evidence_span_ids[0]
    assert any(e.payload.get("result_id") == str(execution.result_id)
               for e in store.spans[span_id].events)


def test_clarification_stops_before_retrieval():
    board, model, store = run(FailedExecutor(), Model(decision="CLARIFY"))
    assert board.stage == "clarify" and not board.sql_candidates
    assert len(model.requests) == 1 and not store.results


def test_retrieval_failure_is_explicit():
    board, model, store = run(FailedExecutor(), retriever=FixtureRetriever(
        target="wrong", knowledge_version="test-v1", items=()))
    assert board.stage == "failed:retrieval" and not board.sql_candidates
    assert len(model.requests) == 1 and not store.results


@pytest.mark.skipif(not os.environ.get("WP07_TEST_CONNINFO"), reason="disposable PostgreSQL required")
def test_real_postgres_unvalidated_result():
    executor = PostgresSqlExecutor(ExecutorConfig(target="financial",
        conninfo=os.environ["WP07_TEST_CONNINFO"], database="financial"))
    board, _, store = run(executor)
    assert board.stage == "awaiting_validation" and board.selected_result is None
    outcome = board.execution_outcomes[0].outcome
    assert outcome.status == ExecutionStatus.SUCCESS and outcome.result.is_complete
    assert decode_value(outcome.result.rows[0][0]) == 5
    assert len(store.results) == 1


def test_shared_azure_adapter_records_model_usage():
    from types import SimpleNamespace

    from app.integrations.llm import AzureModels

    ctx, store = context(), MemoryStore()
    store.usages = []

    async def save_usage(usage):
        store.usages.append(usage)

    store.save_usage = save_usage
    requests = []

    async def create(**body):
        requests.append(body)
        if len(requests) == 1:
            content = '{"decision":"PROCEED","intent":"total","knowledge_needs":["amount"],"reason":"ok"}'
        else:
            content = '{"decision":"PROCEED","sql":"SELECT sum(amount) FROM example","reason":"ok"}'
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            refusal=None, content=content), finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5), _request_id="synthetic")

    recorder = EvidenceRecorder(store, ctx.run_id)
    model = AzureModels(SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),
                        recorder, max_attempts=1)
    interpreter, planner = make_agents(model, ctx.run_id)
    orchestrator = ProposedOrchestrator(interpreter, planner, fixture(), FailedExecutor(),
                                        recorder, store, "CREATE TABLE example (amount integer)")
    board = asyncio.run(orchestrator.run(ctx))
    assert board.stage == "execution_failed"
    assert len(store.usages) == 2 and all(u.run_id == ctx.run_id for u in store.usages)
    assert all(u.span_id in store.spans for u in store.usages)
    assert all(r["response_format"]["json_schema"]["strict"] for r in requests)
    assert "Interpret the user's" in requests[0]["messages"][0]["content"]


def test_incomplete_result_never_becomes_awaiting_validation():
    from app.contracts.models import QueryResult

    class Incomplete:
        async def execute(self, request):
            return SqlOutcome(status=ExecutionStatus.SUCCESS,
                              result=QueryResult(columns=(), rows=(), row_count=0, is_complete=False))

    board, _, _ = run(Incomplete())
    assert board.stage == "execution_failed" and board.selected_result is None
