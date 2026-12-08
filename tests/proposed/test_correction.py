"""Synthetic correction scenarios using the shared PostgreSQL executor."""

import asyncio
import os

import pytest

from app.contracts.models import ErrorInfo, ExecutionStatus, SqlOutcome
from app.contracts.typed_values import decode_value
from app.engines.proposed.agents import make_validator
from app.engines.proposed.models import DIMENSIONS, IntentAssessment, Plan, Validation
from app.engines.proposed.orchestrator import ProposedOrchestrator
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.observability.recorder import EvidenceRecorder
from test_core import MemoryStore, context, fixture


class Interpreter:
    async def run(self, request):
        return IntentAssessment(decision="PROCEED", intent="total amount",
                                knowledge_needs=("amount",), reason="clear")


class Planner:
    def __init__(self, sql):
        self.sql, self.requests = iter(sql), []

    async def run(self, request):
        self.requests.append(request)
        return Plan(decision="PROCEED", sql=next(self.sql), reason="synthetic plan")


class Validator:
    def __init__(self, assessments):
        self.assessments, self.requests = iter(assessments), []

    async def run(self, request):
        self.requests.append(request)
        return next(self.assessments)


def verdict(value, *, missing=()):
    return Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict=value, reason="synthetic issue", evidence="synthetic evidence",
        correction="Use sum(amount)" if value == "REVISE" else None, missing_knowledge=missing,
        requirements=({"requirement": "total amount", "status": "UNMET" if value == "REVISE" else "SUPPORTED", "evidence": "fixture"},))


def execute(sql, verdicts, *, executor=None, max_corrections=2, retriever=None):
    ctx, store = context(), MemoryStore()
    ctx = ctx.model_copy(update={"profile": ctx.profile.model_copy(
        update={"max_correction_attempts": max_corrections})})
    planner, validator = Planner(sql), Validator(verdicts)
    executor = executor or PostgresSqlExecutor(ExecutorConfig(target="financial",
        conninfo=os.environ["WP07_TEST_CONNINFO"], database="financial"))
    orchestrator = ProposedOrchestrator(Interpreter(), planner, retriever or fixture(), executor,
        EvidenceRecorder(store, ctx.run_id), store, "CREATE TABLE example (amount integer)",
        validator=validator)
    return asyncio.run(orchestrator.run(ctx)), store, planner, validator


requires_postgres = pytest.mark.skipif(not os.environ.get("WP07_TEST_CONNINFO"),
                                       reason="disposable PostgreSQL required")


@requires_postgres
def test_correct_candidate_is_independently_accepted():
    board, store, planner, validator = execute(["SELECT sum(amount) FROM example"], [verdict("ACCEPT")])
    assert board.stage == "validated" and board.corrections_used == 0
    assert board.selected_result == board.execution_outcomes[0].result_id
    assert store.results[board.selected_result][0].is_selected
    assert decode_value(board.execution_outcomes[0].outcome.result.rows[0][0]) == 5
    assert validator.requests[0]["question"] == board.original_question
    assert {"schema", "knowledge", "sql", "execution"} <= validator.requests[0].keys()
    assert not any("ground_truth" in key for key in validator.requests[0])
    assert len(planner.requests) == len(validator.requests) == 1


@requires_postgres
def test_semantic_error_is_revised_and_history_linked():
    board, store, planner, validator = execute(
        ["SELECT count(*) FROM example", "SELECT sum(amount) FROM example"],
        [verdict("REVISE"), verdict("ACCEPT")])
    assert board.stage == "validated" and board.corrections_used == 1
    assert [decode_value(e.outcome.result.rows[0][0]) for e in board.execution_outcomes] == [2, 5]
    assert len(board.sql_candidates) == len(board.validation_records) == 2
    assert [v.candidate_id for v in board.validation_records] == [c.candidate_id for c in board.sql_candidates]
    assert planner.requests[1]["feedback"]["source"] == "validator"
    events = store.spans[board.evidence_span_ids[0]].events
    assert sum(e.name == "validation" for e in events) == 2
    assert sum(e.name == "correction" for e in events) == 1
    assert not store.results[board.execution_outcomes[0].result_id][0].is_final_candidate
    assert store.results[board.selected_result][0].is_selected
    assert len(validator.requests) == 2


@requires_postgres
def test_sql_error_is_corrected_without_validator_on_error():
    board, _, planner, validator = execute(
        ["SELECT missing FROM example", "SELECT sum(amount) FROM example"], [verdict("ACCEPT")])
    assert board.stage == "validated" and board.corrections_used == 1
    assert board.execution_outcomes[0].outcome.error.code == "42703"
    assert planner.requests[1]["feedback"]["source"] == "executor"
    assert len(validator.requests) == 1


@requires_postgres
def test_exhaustion_and_no_progress():
    board, store, _, _ = execute(["SELECT count(*) FROM example", "SELECT max(amount) FROM example",
        "SELECT min(amount) FROM example"], [verdict("REVISE")] * 3)
    assert board.stage == "failed:correction_exhausted" and board.corrections_used == 2
    assert len(board.sql_candidates) == len(board.validation_records) == 3
    assert store.results[board.execution_outcomes[-1].result_id][0].is_final_candidate
    assert board.selected_result is None
    board, _, _, _ = execute(["SELECT count(*) FROM example", " select count ( * ) from example ;"],
                              [verdict("REVISE")])
    assert board.stage == "failed:no_progress" and len(board.execution_outcomes) == 1


@requires_postgres
@pytest.mark.parametrize("outcome,stage", [("CANNOT_RESOLVE", "failed:cannot_resolve"),
                                            ("CLARIFY", "clarify")])
def test_validator_terminal_outcomes(outcome, stage):
    board, _, _, _ = execute(["SELECT sum(amount) FROM example"], [verdict(outcome)])
    assert board.stage == stage and board.selected_result is None


def test_infrastructure_error_never_causes_correction():
    class ConnectionFailure:
        async def execute(self, request):
            return SqlOutcome(status=ExecutionStatus.EXECUTION_ERROR,
                error=ErrorInfo(code="08006", message="connection failed", stage="execute"))

    board, _, planner, validator = execute(["SELECT 1"], [], executor=ConnectionFailure())
    assert board.stage == "failed:infrastructure" and board.corrections_used == 0
    assert len(planner.requests) == 1 and not validator.requests


def test_validator_is_a_separate_maf_agent_with_structured_output():
    class Model:
        async def invoke_typed(self, request, output_type):
            assert request.prompt_id == "validator"
            assert "Independently evaluate" in request.content
            assert output_type is Validation
            return verdict("ACCEPT"), None

    ctx = context()
    result = asyncio.run(make_validator(Model(), ctx.run_id).run({"question": "synthetic"}))
    assert result.verdict == "ACCEPT"


@requires_postgres
def test_additional_retrieval_and_zero_quota():
    board, _, planner, _ = execute(["SELECT count(*) FROM example", "SELECT sum(amount) FROM example"],
        [verdict("REVISE", missing=("amount",)), verdict("ACCEPT")])
    assert board.stage == "validated" and len(board.retrieved_knowledge) == 2
    assert len(board.active_knowledge_context.items) == 1
    assert planner.requests[1]["feedback"]["missing_knowledge"] == ["amount"]
    board, _, planner, _ = execute(["SELECT count(*) FROM example"], [verdict("REVISE")],
                                   max_corrections=0)
    assert board.stage == "failed:correction_exhausted" and board.corrections_used == 0
    assert len(planner.requests) == 1


@pytest.mark.skipif(not os.environ.get("WP072_AZURE_ENDPOINT") or
                    not os.environ.get("WP07_TEST_CONNINFO"), reason="live smoke is opt-in")
def test_live_validator_corrects_synthetic_sql():
    from azure.identity.aio import AzureCliCredential

    from app.integrations.llm import AzureModels, azure_client

    async def exercise():
        ctx, store = context(), MemoryStore()
        ctx = ctx.model_copy(update={"original_question":
            "What is the sum of the amount column across all transactions?",
            "profile": ctx.profile.model_copy(update={"processing_timeout_seconds": 90})})
        store.usages = []

        async def save_usage(usage):
            store.usages.append(usage)

        store.save_usage = save_usage
        recorder = EvidenceRecorder(store, ctx.run_id)
        credential = AzureCliCredential()
        client = azure_client(os.environ["WP072_AZURE_ENDPOINT"], credential, timeout=30)
        try:
            model = AzureModels(client, recorder, max_attempts=1, timeout=30)
            validator = make_validator(model, ctx.run_id)
            planner = Planner(["SELECT count(*) FROM example", "SELECT sum(amount) FROM example"])
            executor = PostgresSqlExecutor(ExecutorConfig(target="financial",
                conninfo=os.environ["WP07_TEST_CONNINFO"], database="financial"))
            board = await ProposedOrchestrator(Interpreter(), planner, fixture(), executor, recorder,
                store, "CREATE TABLE example (amount integer)", validator=validator).run(ctx)
            print(f"synthetic run={ctx.run_id} stage={board.stage} calls={len(store.usages)} "
                  f"verdicts={[v.assessment.verdict.value for v in board.validation_records]}")
            assert board.stage == "validated" and board.corrections_used == 1
            assert [v.assessment.verdict.value for v in board.validation_records] == ["REVISE", "ACCEPT"]
            assert len(store.usages) == 2 and all(u.status == "success" for u in store.usages)
            assert [v.invocation_id for v in board.validation_records] == [u.invocation_id for u in store.usages]
            assert [v.model_span_id for v in board.validation_records] == [u.span_id for u in store.usages]
            assert decode_value(board.execution_outcomes[-1].outcome.result.rows[0][0]) == 5
        finally:
            await client.close()
            await credential.close()

    asyncio.run(exercise())


def test_validator_receives_bounded_result_with_honest_omission_count():
    from app.contracts.models import Column, QueryResult
    from app.contracts.typed_values import encode_value

    class LargeResult:
        async def execute(self, request):
            rows = tuple((encode_value("x" * 1000),) for _ in range(25))
            return SqlOutcome(status=ExecutionStatus.SUCCESS,
                result=QueryResult(columns=(Column(name="value", database_type="text"),),
                                   rows=rows, row_count=len(rows), is_complete=True))

    board, _, _, validator = execute(["SELECT 1"], [verdict("CANNOT_RESOLVE")], executor=LargeResult())
    payload = validator.requests[0]["execution"]
    assert board.stage == "failed:cannot_resolve"
    assert payload["result"]["is_complete"] and payload["result"]["row_count"] == 25
    assert payload["rows_included"] < 20 and payload["rows_omitted"] == 25 - payload["rows_included"]


@pytest.mark.parametrize("status,code", [
    (ExecutionStatus.SAFETY_REJECTED, "invalid_sql"),
    (ExecutionStatus.TIMEOUT, "statement_timeout"),
    (ExecutionStatus.RESOURCE_LIMIT, "result_limit"),
])
def test_safety_and_resource_failures_are_not_automatically_corrected(status, code):
    class Failure:
        async def execute(self, request):
            return SqlOutcome(status=status, error=ErrorInfo(code=code, message="failure", stage="execute"))

    board, _, planner, validator = execute(["SELECT 1"], [], executor=Failure())
    assert board.stage == "execution_failed" and board.corrections_used == 0
    assert len(planner.requests) == 1 and not validator.requests


@pytest.mark.skipif(not os.environ.get("WP072_APP_TEST_URL") or
                    not os.environ.get("WP07_TEST_CONNINFO"), reason="disposable databases required")
def test_correction_evidence_is_durable():
    from datetime import UTC, datetime

    from sqlalchemy.ext.asyncio import create_async_engine

    from app.contracts.models import RunRecord, RunStatus
    from app.persistence.store import Store

    url = os.environ["WP072_APP_TEST_URL"]
    assert url.rsplit("/", 1)[-1] == "wp072_test"

    async def exercise():
        engine = create_async_engine(url)
        try:
            ctx, store = context(), Store(engine)
            await store.save_run(RunRecord(context=ctx, status=RunStatus.PROCESSING,
                                           created_at=datetime.now(UTC)))
            planner = Planner(["SELECT count(*) FROM example", "SELECT sum(amount) FROM example"])
            validator = Validator([verdict("REVISE"), verdict("ACCEPT")])
            executor = PostgresSqlExecutor(ExecutorConfig(target="financial",
                conninfo=os.environ["WP07_TEST_CONNINFO"], database="financial"))
            board = await ProposedOrchestrator(Interpreter(), planner, fixture(), executor,
                EvidenceRecorder(store, ctx.run_id), store, "CREATE TABLE example (amount integer)",
                validator=validator).run(ctx)
            assert board.stage == "validated"
            spans, _ = await store.get_evidence(ctx.owner_id, ctx.run_id)
            span = next(s for s in spans if s.span_id == board.evidence_span_ids[0])
            validation_events = [e for e in span.events if e.name == "validation"]
            correction_events = [e for e in span.events if e.name == "correction"]
            assert len(validation_events) == 2 and len(correction_events) == 1
            for i, execution in enumerate(board.execution_outcomes):
                record = await store.get_result(ctx.owner_id, ctx.run_id, execution.result_id)
                assert record.candidate_id == board.sql_candidates[i].candidate_id
                assert validation_events[i].payload["result_id"] == str(execution.result_id)
                assert record.is_final_candidate is (i == 1)
                assert record.is_selected is (i == 1) and not record.is_delivered
            assert correction_events[0].payload["result_id"] == str(board.execution_outcomes[0].result_id)
        finally:
            await engine.dispose()

    asyncio.run(exercise())


@requires_postgres
def test_execution_error_exhausts_correction_quota():
    board, store, planner, validator = execute(
        ["SELECT absent_one FROM example", "SELECT absent_two FROM example",
         "SELECT absent_three FROM example"], [])
    assert board.stage == "failed:correction_exhausted" and board.corrections_used == 2
    assert len(board.execution_outcomes) == 3 and not validator.requests
    assert all(e.outcome.error.code == "42703" for e in board.execution_outcomes)
    assert len(planner.requests) == 3
    assert store.results[board.execution_outcomes[-1].result_id][0].is_final_candidate


def test_validator_infrastructure_failure_does_not_become_a_verdict():
    class BrokenValidator:
        async def run(self, request):
            raise ConnectionError("synthetic")

    class SuccessExecutor:
        async def execute(self, request):
            from app.contracts.models import QueryResult
            return SqlOutcome(status=ExecutionStatus.SUCCESS,
                              result=QueryResult(columns=(), rows=(), row_count=0, is_complete=True))

    ctx, store = context(), MemoryStore()
    board = asyncio.run(ProposedOrchestrator(Interpreter(), Planner(["SELECT 1"]), fixture(),
        SuccessExecutor(), EvidenceRecorder(store, ctx.run_id), store, "schema",
        validator=BrokenValidator()).run(ctx))
    assert board.stage == "failed:validator" and not board.validation_records
    assert board.corrections_used == 0 and board.selected_result is None
