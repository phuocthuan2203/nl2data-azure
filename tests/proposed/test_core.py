"""Exercise the real MAF agent boundary and deterministic orchestration."""

import asyncio
import os
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.contracts.models import (
    ExecutionProfile, ExecutionStatus, Interaction, KnowledgeItem, RunContext, SqlOutcome,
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
        return Plan(decision="PROCEED", sql=self.sql, reason="test", requirements=("total amount",)), None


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


def test_scripted_clarification_continuation_transfers_original_requirements():
    ctx = context().model_copy(update={"original_question":
        "Count active accounts by region, ordered by count; which region?"})
    question = "Do you mean the customer's region or the branch's region?"
    seen = []

    class Interpreter:
        async def run(self, request):
            seen.append(("interpret", request))
            if not request["history"]:
                return IntentAssessment(decision="CLARIFY", intent="count active accounts by region",
                    knowledge_needs=(), reason=question)
            return IntentAssessment(decision="PROCEED",
                intent="count active accounts by branch region, ordered by count",
                knowledge_needs=("account branch region",), reason="resolved")

    class Planner:
        async def run(self, request):
            seen.append(("plan", request))
            return Plan(decision="PROCEED", sql="SELECT 1", reason="fixture")

    store = MemoryStore()
    orchestrator = ProposedOrchestrator(Interpreter(), Planner(), fixture(), FailedExecutor(),
        EvidenceRecorder(store, ctx.run_id), store, "CREATE TABLE example (amount integer)")

    async def exercise():
        initial = await orchestrator.run(ctx)
        assert initial.stage == "clarify" and initial.terminal_message == question
        continued = ctx.model_copy(update={"interactions": (Interaction(
            clarification=question, reply="Branch region"),)})
        return await orchestrator.run(continued, previous_board=initial)

    board = asyncio.run(exercise())
    assert board.stage == "execution_failed"  # Deliberate executor fixture, after planning.
    planner_input = next(payload for stage, payload in seen if stage == "plan")
    assert planner_input["question"] == ctx.original_question
    assert planner_input["history"] == [{"clarification": question, "reply": "Branch region"}]
    assert planner_input["intent"]["intent"] == "count active accounts by branch region, ordered by count"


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
            content = '{"decision":"PROCEED","sql":"SELECT sum(amount) FROM example","reason":"ok","requirements":["total amount"]}'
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


@pytest.mark.parametrize("decision", ["CLARIFY", "REFUSE"])
def test_planner_terminal_decisions_skip_execution(decision):
    class TerminalModel(Model):
        async def invoke_typed(self, request, output_type):
            if output_type is Plan:
                self.requests.append(request)
                return Plan(decision=decision, sql=None, reason="needs further action"), None
            return await super().invoke_typed(request, output_type)

    class MustNotExecute:
        async def execute(self, request):
            pytest.fail("terminal planner decision must not execute SQL")

    board, model, store = run(MustNotExecute(), TerminalModel())
    assert board.stage == decision.lower()
    assert board.plan.reason == "needs further action" and not board.sql_candidates
    assert len(model.requests) == 2 and not store.results


def test_persistence_failure_retains_candidate_and_outcome():
    class BrokenStore(MemoryStore):
        async def save_result(self, record, *, span_id=None):
            raise OSError("synthetic")

    board, _, _ = run(FailedExecutor(), store=BrokenStore())
    assert board.stage == "failed:persistence"
    assert board.execution_outcomes[0].candidate_id == board.sql_candidates[0].candidate_id
    assert board.selected_result is None


def test_model_failure_and_processing_timeout_are_not_refusals():
    class BadModel(Model):
        async def invoke_typed(self, request, output_type):
            raise RuntimeError("synthetic")

    board, _, store = run(FailedExecutor(), BadModel())
    assert board.stage == "failed:interpreter" and not store.results

    class SlowRetriever:
        async def retrieve(self, request):
            await asyncio.sleep(1)

    ctx, store = context(), MemoryStore()
    ctx = ctx.model_copy(update={"profile": ctx.profile.model_copy(
        update={"processing_timeout_seconds": 0.01})})
    interpreter, planner = make_agents(Model(), ctx.run_id)
    orchestrator = ProposedOrchestrator(interpreter, planner, SlowRetriever(), FailedExecutor(),
        EvidenceRecorder(store, ctx.run_id), store, "schema")
    board = asyncio.run(orchestrator.run(ctx))
    assert board.stage == "failed:retrieval" and board.intent_assessment is not None
    assert not store.results


@pytest.mark.skipif(not os.environ.get("WP07_AZURE_ENDPOINT") or
                    not os.environ.get("WP07_TEST_CONNINFO"), reason="Azure and PostgreSQL required")
def test_live_azure_and_local_postgres_slice():
    from azure.identity.aio import AzureCliCredential

    from app.integrations.llm import AzureModels, azure_client

    async def exercise():
        ctx, store = context(), MemoryStore()
        ctx = ctx.model_copy(update={"original_question":
            "What is the total amount across all recorded transactions?"})
        store.usages = []

        async def save_usage(usage):
            store.usages.append(usage)

        store.save_usage = save_usage
        recorder = EvidenceRecorder(store, ctx.run_id)
        credential = AzureCliCredential()
        client = azure_client(os.environ["WP07_AZURE_ENDPOINT"], credential, timeout=30)
        try:
            model = AzureModels(client, recorder, max_attempts=1, timeout=30)
            interpreter, planner = make_agents(model, ctx.run_id)
            executor = PostgresSqlExecutor(ExecutorConfig(target="financial",
                conninfo=os.environ["WP07_TEST_CONNINFO"], database="financial"))
            retriever = FixtureRetriever(target="financial", knowledge_version="test-v1", items=(
                KnowledgeItem(knowledge_id="K-SYNTHETIC", content="Each example row represents "
                    "one recorded transaction, and amount is its transaction amount.", rank=1,
                    provenance="synthetic fixture"),))
            orchestrator = ProposedOrchestrator(interpreter, planner, retriever, executor, recorder,
                store, "CREATE TABLE example (amount integer NOT NULL);")
            # Two calls maximum; the original profile's 10s is insufficient for a live smoke.
            ctx = ctx.model_copy(update={"profile": ctx.profile.model_copy(
                update={"processing_timeout_seconds": 90})})
            board = await orchestrator.run(ctx)
            print(f"synthetic run={ctx.run_id} stage={board.stage} model_attempts={len(store.usages)}")
            assert board.stage == "awaiting_validation"
            assert len(store.usages) == 2 and all(u.status == "success" for u in store.usages)
            assert decode_value(board.execution_outcomes[0].outcome.result.rows[0][0]) == 5
            assert board.selected_result is None
            result, span_id = store.results[board.execution_outcomes[0].result_id]
            assert result.candidate_id == board.sql_candidates[0].candidate_id
            assert span_id == board.evidence_span_ids[0] and span_id in store.spans
        finally:
            await client.close()
            await credential.close()

    asyncio.run(exercise())


@pytest.mark.skipif(not os.environ.get("WP07_APP_TEST_URL") or
                    not os.environ.get("WP07_TEST_CONNINFO"), reason="disposable databases required")
def test_postgres_durable_result_and_evidence():
    from datetime import UTC, datetime

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.contracts.models import RunRecord, RunStatus
    from app.persistence.schema import Result
    from app.persistence.store import Store

    url = os.environ["WP07_APP_TEST_URL"]
    assert url.rsplit("/", 1)[-1] == "wp07_test"
    migration = Config()
    migration.set_main_option("script_location", "migrations")
    migration.set_main_option("sqlalchemy.url", url)
    command.upgrade(migration, "head")

    async def exercise():
        engine = create_async_engine(url)
        try:
            store, ctx = Store(engine), context()
            await store.save_run(RunRecord(context=ctx, status=RunStatus.PROCESSING,
                                           created_at=datetime.now(UTC)))
            interpreter, planner = make_agents(Model(), ctx.run_id)
            executor = PostgresSqlExecutor(ExecutorConfig(target="financial",
                conninfo=os.environ["WP07_TEST_CONNINFO"], database="financial"))
            board = await ProposedOrchestrator(interpreter, planner, fixture(), executor,
                EvidenceRecorder(store, ctx.run_id), store,
                "CREATE TABLE example (amount integer)").run(ctx)
            assert board.stage == "awaiting_validation"
            result_id = board.execution_outcomes[0].result_id
            record = await store.get_result(ctx.owner_id, ctx.run_id, result_id)
            spans, _ = await store.get_evidence(ctx.owner_id, ctx.run_id)
            assert record.candidate_id == board.sql_candidates[0].candidate_id
            assert decode_value(record.outcome.result.rows[0][0]) == 5
            assert not record.is_selected and not record.is_delivered
            span = next(s for s in spans if s.span_id == board.evidence_span_ids[0])
            assert any(e.payload.get("result_id") == str(result_id) for e in span.events)
            async with store.sessions() as session:
                row = await session.scalar(select(Result).where(Result.result_id == result_id))
                assert row.span_id == span.span_id
            assert await store.get_result("other", ctx.run_id, result_id) is None
        finally:
            await engine.dispose()

    try:
        asyncio.run(exercise())
    finally:
        command.downgrade(migration, "base")


@pytest.mark.parametrize("status", [ExecutionStatus.EXECUTION_ERROR, ExecutionStatus.TIMEOUT])
def test_sql_execution_span_records_failed_outcome(status):
    class Executor:
        async def execute(self, request):
            return SqlOutcome(status=status)

    board, _, store = run(Executor())
    execution = board.execution_outcomes[0]
    sql_span = next(span for span in store.spans.values() if span.operation == "sql.execute")
    assert sql_span.parent_span_id == board.evidence_span_ids[0]
    assert sql_span.started_at <= sql_span.ended_at
    assert sql_span.attributes["candidate_id"] == str(execution.candidate_id)
    assert sql_span.attributes["result_id"] == str(execution.result_id)
    assert sql_span.events[0].payload["status"] == status.value
