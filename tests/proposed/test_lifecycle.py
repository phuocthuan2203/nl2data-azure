"""Run Manager lifecycle with synthetic graph fixtures and local PostgreSQL."""

import asyncio
import json
import os
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import Action, ExecutionProfile, KnowledgeItem, Relationship, RunStatus, StartRequest
from app.contracts.typed_values import decode_value
from app.engines.proposed import ProposedEngine
from app.engines.proposed.fixtures import FixtureRetriever
from app.engines.proposed.models import DIMENSIONS, IntentAssessment, Plan, Validation
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.persistence.store import Store


@pytest.mark.skipif(not os.environ.get("WP073_TEST_PORT"), reason="disposable PostgreSQL required")
def test_complete_proposed_lifecycle():
    port = int(os.environ["WP073_TEST_PORT"])
    assert 1024 < port < 65536
    url = f"postgresql+psycopg://postgres@127.0.0.1:{port}/wp073_test"
    retrieval_requests = []

    class Interpreter:
        async def run(self, request):
            question, history = request["question"], request["history"]
            if question == "technical":
                raise ConnectionError("synthetic")
            if question == "out_of_scope":
                return IntentAssessment(decision="REFUSE", intent="unrelated", knowledge_needs=(),
                                        reason="This request is outside the data scope.")
            if question == "interpreter_clarify" and not history:
                return IntentAssessment(decision="CLARIFY", intent="total", knowledge_needs=("amount",),
                                        reason="Which transactions?")
            needs = ("amount", "status") if question == "additional" and history else ("amount",)
            return IntentAssessment(decision="PROCEED", intent="total", knowledge_needs=needs, reason="clear")

    class Planner:
        async def run(self, request):
            question, history = request["question"], request["history"]
            assert any(item["knowledge_id"] == "K1" and item["relationships"][0]["target_id"] == "K2"
                       for item in request["knowledge"]["items"])
            if question in {"planner_clarify", "additional"} and not history:
                return Plan(decision="CLARIFY", sql=None, reason="Which transactions?")
            if question == "unanswerable":
                return Plan(decision="REFUSE", sql=None, reason="The requested data is unavailable.")
            if question == "typed":
                sql = "SELECT 12.30::numeric, DATE '2020-01-02', NULL, ARRAY[1,2]"
            elif question == "corrected":
                sql = "SELECT sum(amount) FROM example" if request.get("feedback") else "SELECT count(*) FROM example"
            elif question == "quota":
                if request.get("feedback"):
                    sql = "SELECT sum(amount) FROM example"
                elif history:
                    sql = "SELECT max(amount) FROM example"
                else:
                    sql = "SELECT count(*) FROM example"
            elif question == "exhaustion":
                previous = request.get("previous_sql", "")
                sql = ("SELECT max(amount) FROM example" if "count" in previous else
                       "SELECT min(amount) FROM example" if "max" in previous else
                       "SELECT count(*) FROM example")
            else:
                sql = "SELECT sum(amount) FROM example"
            return Plan(decision="PROCEED", sql=sql, reason="synthetic")

    class Validator:
        async def run(self, request):
            question, history, sql = request["question"], request["history"], request["sql"]
            if question == "cannot_resolve":
                decision = "CANNOT_RESOLVE"
            elif question == "validator_clarify" and not history:
                decision = "CLARIFY"
            elif question == "quota" and "sum" in sql and not history:
                decision = "CLARIFY"
            elif question == "exhaustion" or (question == "quota" and (history or "count" in sql)):
                decision = "REVISE"
            elif question == "corrected" and "count" in sql:
                decision = "REVISE"
            else:
                decision = "ACCEPT"
            return Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict=decision, reason="Which transactions?" if decision == "CLARIFY" else "synthetic",
                evidence="synthetic", correction="Use sum(amount)" if decision == "REVISE" else None,
                missing_knowledge=(), requirements=({"requirement": "total amount",
                    "status": "UNMET" if decision == "REVISE" else "SUPPORTED", "evidence": "fixture"},))

    class Retriever(FixtureRetriever):
        async def retrieve(self, request):
            retrieval_requests.append((request.question, request.needs, len(request.history)))
            return await super().retrieve(request)

    async def exercise():
        db = create_async_engine(url)
        store = Store(db)
        profile = ExecutionProfile(name="test", version="1", model="fixture",
            max_clarification_turns=2, max_correction_attempts=2, sql_timeout_seconds=3,
            processing_timeout_seconds=10, knowledge_version="fixture-v1", data_version="1", prompt_version="1")
        retriever = Retriever(target="financial", knowledge_version="fixture-v1", items=(
            KnowledgeItem(knowledge_id="K1", content="Each amount is a transaction value", rank=1,
                          provenance="graph fixture", relationships=(Relationship(source_id="K1",
                          relation="depends_on", target_id="K2"),)),
            KnowledgeItem(knowledge_id="K2", content="A transaction has an amount", rank=2,
                          provenance="graph fixture")))
        executor = PostgresSqlExecutor(ExecutorConfig(target="financial", database="financial",
            conninfo=f"host=127.0.0.1 port={port} dbname=financial user=wp07_reader"))
        engine = ProposedEngine(store=store, model_factory=None, retriever_factory=lambda _: retriever,
            executor=executor, schema_by_target={"financial": "CREATE TABLE example (amount integer);"},
            agent_factory=lambda _: (Interpreter(), Planner(), Validator()))
        profiles = {"test": profile, "no_clarify": profile.model_copy(
            update={"name": "no_clarify", "max_clarification_turns": 0})}
        manager = RunManager(store, {"proposed": engine}, profiles)
        await manager.open()

        async def submit(question, profile_name="test"):
            run = await manager.start("owner", StartRequest(engine="proposed", target="financial",
                                                               question=question, profile=profile_name))
            await manager.queue.join()
            return await manager.poll("owner", run.run_id)

        async def resume(view):
            await manager.resume("owner", view.run_id, "all transactions")
            await manager.queue.join()
            return await manager.poll("owner", view.run_id)

        async def board(view):
            record = await store.get_run("owner", view.run_id)
            return json.loads(record.context.engine_state_json)["board"]

        try:
            initial = await submit("correct")
            assert initial.status == RunStatus.COMPLETED and initial.terminal_action == Action.ANSWER
            assert decode_value((await manager.result("owner", initial.run_id)).result.rows[0][0]) == 5
            corrected = await submit("corrected")
            assert corrected.terminal_action == Action.ANSWER
            corrected_board = await board(corrected)
            assert corrected_board["corrections_used"] == 1 and len(corrected_board["validation_records"]) == 2
            spans = (await manager.evidence("owner", corrected.run_id)).spans
            assert sum(e.name == "validation" for s in spans for e in s.events) == 2
            for question in ("interpreter_clarify", "planner_clarify", "validator_clarify", "additional"):
                waiting = await submit(question)
                assert waiting.status == RunStatus.WAITING and waiting.response.message == "Which transactions?"
                if question == "validator_clarify":
                    await manager.close()
                    manager = RunManager(store, {"proposed": engine}, profiles)
                    await manager.open()
                completed = await resume(waiting)
                assert completed.status == RunStatus.COMPLETED and completed.terminal_action == Action.ANSWER
                state = await board(completed)
                assert state["original_question"] == question and state["interactions"][0]["reply"] == "all transactions"
                calls = [r for r in retrieval_requests if r[0] == question]
                if question in {"planner_clarify", "validator_clarify"}:
                    assert len(calls) == 2
                if question == "additional":
                    assert len(calls) == 2 and "status" in calls[-1][1]
            waiting = await submit("quota")
            assert waiting.status == RunStatus.WAITING and (await board(waiting))["corrections_used"] == 1
            failed = await resume(waiting)
            assert failed.status == RunStatus.FAILED and failed.outcome_reason == "failed_correction_exhausted"
            state = await board(failed)
            assert state["corrections_used"] == 2 and len(state["execution_outcomes"]) == 4
            assert len(state["evidence_span_ids"]) == 2
            assert all(item["outcome"]["result"] is None for item in state["execution_outcomes"])
            for record in state["execution_outcomes"]:
                assert await store.get_result("owner", failed.run_id, record["result_id"])
            limited = await submit("interpreter_clarify", "no_clarify")
            assert limited.status == RunStatus.COMPLETED and limited.terminal_action == Action.REFUSE
            assert limited.outcome_reason == "clarification_limit"
            assert await store.get_result("other", initial.run_id, initial.response.delivered_result_id) is None
            for question in ("out_of_scope", "unanswerable"):
                refused = await submit(question)
                assert refused.status == RunStatus.COMPLETED and refused.terminal_action == Action.REFUSE
            for question, reason in (("exhaustion", "failed_correction_exhausted"),
                                     ("cannot_resolve", "failed_cannot_resolve"),
                                     ("technical", "failed_interpreter")):
                failed = await submit(question)
                assert failed.status == RunStatus.FAILED and failed.terminal_action is None
                assert failed.outcome_reason == reason
            typed = await submit("typed")
            result = (await manager.result("owner", typed.run_id)).result
            assert [decode_value(cell) for cell in result.rows[0]] == [Decimal("12.30"),
                __import__("datetime").date(2020, 1, 2), None, [1, 2]]
            assert result.is_complete and result.row_count == 1
        finally:
            await manager.close()
            await db.dispose()

    asyncio.run(exercise())


@pytest.mark.skipif(not os.environ.get("WP073_TEST_PORT"), reason="disposable PostgreSQL required")
def test_real_maf_agents_use_shared_model_and_selected_result():
    from datetime import UTC, datetime
    from uuid import uuid4

    from app.contracts.models import RunContext, RunRecord

    class ScriptedModel:
        def __init__(self):
            self.calls = []

        async def invoke_typed(self, request, output_type):
            self.calls.append((request.prompt_id, request.content))
            if output_type is IntentAssessment:
                result = IntentAssessment(decision="PROCEED", intent="total", knowledge_needs=("amount",), reason="clear")
            elif output_type is Plan:
                result = Plan(decision="PROCEED", sql="SELECT sum(amount) FROM example", reason="calculate")
            elif output_type is Validation:
                result = Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict="ACCEPT", reason="matches", evidence="query and schema",
                                    correction=None, missing_knowledge=(), requirements=({"requirement": "total amount",
                    "status": "SUPPORTED", "evidence": "fixture"},))
            else:
                raise AssertionError("unexpected output type")
            return result, None

    async def exercise():
        port = int(os.environ["WP073_TEST_PORT"])
        db = create_async_engine(f"postgresql+psycopg://postgres@127.0.0.1:{port}/wp073_test")
        try:
            store, model = Store(db), ScriptedModel()
            profile = ExecutionProfile(name="test", version="1", model="fixture",
                max_clarification_turns=2, max_correction_attempts=2, sql_timeout_seconds=3,
                processing_timeout_seconds=10, knowledge_version="fixture-v1", data_version="1", prompt_version="1")
            ctx = RunContext(run_id=uuid4(), owner_id="owner", engine="proposed", target="financial",
                             original_question="What is the total?", profile=profile)
            await store.save_run(RunRecord(context=ctx, status=RunStatus.PROCESSING, created_at=datetime.now(UTC)))
            fixture = FixtureRetriever(target="financial", knowledge_version="fixture-v1", items=(
                KnowledgeItem(knowledge_id="K1", content="Amounts represent transactions", rank=1,
                              provenance="graph fixture"),))
            engine = ProposedEngine(store=store, model_factory=lambda _: model,
                retriever_factory=lambda _: fixture, executor=PostgresSqlExecutor(ExecutorConfig(
                    target="financial", database="financial",
                    conninfo=f"host=127.0.0.1 port={port} dbname=financial user=wp07_reader")),
                schema_by_target={"financial": "CREATE TABLE example (amount integer);"})
            result = await engine.start(ctx)
            assert result.status == RunStatus.COMPLETED and result.action == Action.ANSWER
            assert [call[0] for call in model.calls] == ["interpreter", "planner", "validator"]
            assert "CREATE TABLE example" not in model.calls[0][1]
            assert "K1" in model.calls[1][1] and "K1" in model.calls[2][1]
            selected = await store.get_result("owner", ctx.run_id, result.result_reference)
            assert selected.is_selected and not selected.is_delivered
            assert decode_value(selected.outcome.result.rows[0][0]) == 5
        finally:
            await db.dispose()

    asyncio.run(exercise())
