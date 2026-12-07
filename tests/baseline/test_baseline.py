"""Behavior and local integration tests using synthetic questions and data."""

import asyncio
import json
import os
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import (
    Action,
    Column,
    ExecutionProfile,
    ExecutionStatus,
    QueryResult,
    ResultRecord,
    RunStatus,
    SqlOutcome,
    StartRequest,
)
from app.contracts.typed_values import decode_value, encode_value
from app.engines.baseline import BaselineEngine
from app.integrations.llm import AzureModels
from app.integrations.search.adapter import EvidenceSearchRetriever, SearchConfig
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.persistence.store import Store
from app.response import compose_result


def test_composer_checks_candidate_and_completeness():
    run, candidate = uuid4(), uuid4()
    result = ResultRecord(
        result_id=uuid4(),
        run_id=run,
        candidate_id=candidate,
        sql="SELECT 1",
        outcome=SqlOutcome(
            status=ExecutionStatus.SUCCESS,
            result=QueryResult(
                columns=(Column(name="n", database_type="int4"),),
                rows=((encode_value(1),),),
                row_count=1,
                is_complete=True,
            ),
        ),
        is_final_candidate=True,
        is_selected=True,
        is_delivered=False,
    )
    assert (
        compose_result(run_id=run, candidate_id=candidate, result=result).delivered_result_id
        == result.result_id
    )
    with pytest.raises(ValueError):
        compose_result(run_id=uuid4(), candidate_id=candidate, result=result)
    with pytest.raises(ValueError):
        compose_result(
            run_id=run,
            candidate_id=candidate,
            result=result.model_copy(update={"is_selected": False}),
        )
    incomplete = result.outcome.result.model_copy(update={"is_complete": False})
    with pytest.raises(ValueError):
        compose_result(
            run_id=run,
            candidate_id=candidate,
            result=result.model_copy(
                update={"outcome": SqlOutcome(status=ExecutionStatus.SUCCESS, result=incomplete)}
            ),
        )


@pytest.mark.skipif(not os.getenv("WP05_TEST_PORT"), reason="dedicated PostgreSQL required")
def test_integrated_baseline_lifecycle():
    port = int(os.environ["WP05_TEST_PORT"])
    assert 1024 < port < 65536
    url = f"postgresql+psycopg://postgres@127.0.0.1:{port}/wp05_test"
    cfg = Config()
    cfg.set_main_option("script_location", "migrations")
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    async def run():
        db = create_async_engine(url)
        store = Store(db)
        profile = ExecutionProfile(
            name="test",
            version="1",
            model="fixture",
            max_clarification_turns=1,
            max_correction_attempts=0,
            sql_timeout_seconds=3,
            processing_timeout_seconds=10,
            knowledge_version="fixture-v1",
            data_version="fixture",
            prompt_version="1",
        )
        seen = []

        async def chat(**kwargs):
            content = kwargs["messages"][0]["content"]
            payload = json.loads(content.split("INPUT DATA (JSON):\n", 1)[1])
            seen.append(payload)
            assert "CREATE TABLE public.account" in payload["structural_schema"]
            assert "CREATE TABLE public.trans" in payload["structural_schema"]
            question = payload["original_question"]
            if question == "clarify" and not payload["clarifications"]:
                decision = {"action": "clarify", "sql": None, "message": "Which status?"}
            elif question == "unsupported":
                decision = {"action": "refuse", "sql": None, "message": "Data is unavailable."}
            else:
                sql = {
                    "schema": "SELECT a.account_id FROM account a JOIN loan l ON a.account_id = l.account_id ORDER BY a.account_id",
                    "business": "SELECT sum(amount) AS total FROM loan WHERE status = 'A'",
                    "clarify": "SELECT count(*) FROM loan WHERE status = 'B'",
                    "failure": "SELECT * FROM no_such_table",
                    "typed": "SELECT 12.30::numeric, DATE '2020-01-02', NULL, ARRAY[1,2]",
                }[question]
                if question == "business":
                    assert "status A means settled" in payload["business_knowledge"][0]["content"]
                if question == "clarify":
                    assert payload["clarifications"] == [
                        {"clarification": "Which status?", "reply": "B"}
                    ]
                decision = {"action": "answer", "sql": sql, "message": None}
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(refusal=None, content=json.dumps(decision)),
                        finish_reason="stop",
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=11, completion_tokens=7),
                _request_id="synthetic",
            )

        async def embed(**kwargs):
            return SimpleNamespace(
                data=[SimpleNamespace(index=0, embedding=[0.1, 0.2, 0.3])],
                usage=SimpleNamespace(prompt_tokens=3, completion_tokens=None),
                _request_id="synthetic",
            )

        class Search:
            async def search(self, body):
                return {
                    "value": [
                        {
                            "id": "fixture-1",
                            "target": "financial",
                            "knowledge_version": "fixture-v1",
                            "embedding_model": "text-embedding-3-small",
                            "content": "In this synthetic fixture status A means settled.",
                            "provenance": "synthetic",
                            "dependency_ids": [],
                        }
                    ]
                }

        client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=chat)),
            embeddings=SimpleNamespace(create=embed),
        )

        def models(recorder, parent=None):
            return AzureModels(
                client, recorder, dimensions=3, max_attempts=1, parent_span_id=parent
            )

        def retrieval(recorder):
            return EvidenceSearchRetriever(
                Search(),
                lambda span: models(recorder, span),
                recorder,
                lambda text: len(text.split()),
                SearchConfig(dimensions=3),
            )

        schema = Path("data/financial/schema/schema.sql").read_text()
        executor = PostgresSqlExecutor(
            ExecutorConfig(
                target="financial",
                conninfo=f"host=127.0.0.1 port={port} dbname=financial user=wp05_reader",
            )
        )
        baseline = BaselineEngine(
            store=store,
            model_factory=models,
            retriever_factory=retrieval,
            executor=executor,
            schema_by_target={"financial": schema},
        )
        manager = RunManager(store, {"baseline": baseline}, {"test": profile})
        await manager.open()

        async def submit(question):
            view = await manager.start(
                "owner",
                StartRequest(
                    engine="baseline", target="financial", question=question, profile="test"
                ),
            )
            await manager.queue.join()
            return await manager.poll("owner", view.run_id)

        try:
            schema_view = await submit("schema")
            assert schema_view.status == RunStatus.COMPLETED
            rows = (await manager.result("owner", schema_view.run_id)).result.rows
            assert [decode_value(r[0]) for r in rows] == [1, 2]
            business = await submit("business")
            assert decode_value(
                (await manager.result("owner", business.run_id)).result.rows[0][0]
            ) == Decimal("12.30")
            clarification = await submit("clarify")
            assert (
                clarification.status == RunStatus.WAITING
                and clarification.initial_action == Action.CLARIFY
            )
            await manager.resume("owner", clarification.run_id, "B")
            await manager.queue.join()
            resumed = await manager.poll("owner", clarification.run_id)
            assert (
                resumed.status == RunStatus.COMPLETED and resumed.initial_action == Action.CLARIFY
            )
            assert resumed.terminal_action == Action.ANSWER
            assert (
                decode_value((await manager.result("owner", resumed.run_id)).result.rows[0][0]) == 1
            )
            refusal = await submit("unsupported")
            assert (
                refusal.status == RunStatus.COMPLETED and refusal.terminal_action == Action.REFUSE
            )
            failure = await submit("failure")
            assert failure.status == RunStatus.FAILED and failure.terminal_action is None
            assert failure.error.stage == "execute"
            typed = await submit("typed")
            row = (await manager.result("owner", typed.run_id)).result.rows[0]
            assert [decode_value(cell) for cell in row] == [
                Decimal("12.30"),
                __import__("datetime").date(2020, 1, 2),
                None,
                [1, 2],
            ]
            original_save = store.save_result
            saved = []

            async def fail_after_save(record, **kwargs):
                await original_save(record, **kwargs)
                saved.append(record.result_id)
                raise RuntimeError("injected persistence failure")

            store.save_result = fail_after_save
            try:
                failed_delivery = await submit("schema")
            finally:
                store.save_result = original_save
            assert failed_delivery.status == RunStatus.FAILED
            assert failed_delivery.response is None
            with pytest.raises(LookupError):
                await manager.result("owner", failed_delivery.run_id)
            persisted = await store.get_result("owner", failed_delivery.run_id, saved[0])
            assert not persisted.is_delivered
            evidence = await manager.evidence("owner", resumed.run_id)
            assert len(evidence.usage) == 4
            assert {s.operation for s in evidence.spans} >= {
                "baseline",
                "retrieval",
                "model.invoke",
            }
            assert any(
                s.attributes.get("prompt_version") == baseline.prompt.version
                for s in evidence.spans
            )
            assert len([p for p in seen if p["original_question"] == "failure"]) == 1
        finally:
            await manager.close()
            await db.dispose()

    asyncio.run(run())


@pytest.mark.parametrize("status", [ExecutionStatus.SUCCESS, ExecutionStatus.EXECUTION_ERROR,
                                    ExecutionStatus.TIMEOUT])
def test_sql_span_records_outcomes(status):
    from types import SimpleNamespace
    from app.contracts.models import RetrievalResult
    from app.application.public_evidence import public_span
    from app.contracts.models import RunContext

    class Store:
        def __init__(self):
            self.spans = {}
            self.results = {}

        async def save_span(self, span):
            self.spans[span.span_id] = span

        async def save_result(self, result):
            self.results[result.result_id] = result

    class Executor:
        async def execute(self, request):
            query = QueryResult(columns=(), rows=(), row_count=0, is_complete=True)
            return SqlOutcome(status=status, result=query if status == ExecutionStatus.SUCCESS else None)

    class Retriever:
        async def retrieve(self, request):
            return RetrievalResult(items=())

    class Model:
        async def invoke(self, request):
            return SimpleNamespace(content='{"action":"answer","sql":"SELECT 1","message":null}')

    store = Store()
    ctx = RunContext(run_id=uuid4(), owner_id="owner", engine="baseline", target="financial",
        original_question="question", profile=ExecutionProfile(name="fixture", version="1",
        model="fixture", max_clarification_turns=2, max_correction_attempts=2,
        sql_timeout_seconds=1, processing_timeout_seconds=2, knowledge_version="1",
        data_version="1", prompt_version="1"))
    engine = BaselineEngine(store=store, model_factory=lambda _: Model(),
        retriever_factory=lambda _: Retriever(), executor=Executor(),
        schema_by_target={"financial": "CREATE TABLE example (id integer)"})
    asyncio.run(engine.start(ctx))
    measured = next(s for s in store.spans.values() if s.operation == "sql.execute")
    assert measured.started_at <= measured.ended_at
    assert measured.events[0].payload["status"] == status.value
    result = next(iter(store.results.values()))
    assert measured.attributes["candidate_id"] == str(result.candidate_id)
    assert measured.attributes["result_id"] == str(result.result_id)
    assert public_span(measured).events[0].payload["status"] == status.value
