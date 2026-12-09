"""End-to-end engine checks with scaled deadlines and synthetic providers."""

import asyncio
import json
import os
import time
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from app.application.deadline import run_deadline
from app.contracts.models import (Column, ExecutionProfile, ExecutionStatus, KnowledgeItem,
                                  QueryResult, RetrievalResult, RunContext, RunRecord, RunStatus, SqlOutcome, Usage)
from app.contracts.typed_values import encode_value
from app.engines.baseline.engine import BaselineEngine
from app.engines.proposed.engine import ProposedEngine
from app.engines.proposed.models import DIMENSIONS, IntentAssessment, Plan, Validation
from app.integrations.search.adapter import _EvidenceTransport
from app.integrations.search.transport import SearchTransportError


class Store:
    def __init__(self):
        self.spans, self.results, self.usage = {}, {}, []

    async def save_span(self, span):
        self.spans[span.span_id] = span

    async def save_result(self, record, **kwargs):
        self.results[record.result_id] = record

    async def save_usage(self, usage):
        self.usage.append(usage)

    async def save_engine_state(self, run_id, state):
        self.state = state

    async def get_result(self, owner, run_id, result_id):
        return self.results[result_id]


class Executor:
    async def execute(self, request):
        await asyncio.sleep(.02)
        result = QueryResult(columns=(Column(name="total", database_type="int4"),),
                             rows=((encode_value(5),),), row_count=1, is_complete=True)
        return SqlOutcome(status=ExecutionStatus.SUCCESS, result=result)


class Transport:
    def __init__(self, first_delay=.04):
        self.calls, self.first_delay = 0, first_delay

    async def search(self, body):
        self.calls += 1
        await asyncio.sleep(self.first_delay if self.calls == 1 else .04)
        if self.calls == 1:
            raise SearchTransportError("synthetic transient", category="connection", retryable=True)
        return {"ok": True}


class Retriever:
    count_tokens = staticmethod(lambda value: len(value))

    def __init__(self, recorder, transport):
        self.transport = _EvidenceTransport(transport, recorder, None)

    async def retrieve(self, request):
        await self.transport.search({})
        return RetrievalResult(items=(KnowledgeItem(knowledge_id="K1", content="synthetic",
                                rank=1, provenance="fixture"),))


class Agent:
    def __init__(self, stage, delay):
        self.stage, self.calls, self.delay = stage, 0, delay
        self.recorder = None

    async def run(self, request):
        self.calls += 1
        async with self.recorder.span("model.invoke", attributes={"kind": "chat", "prompt_id": self.stage}) as span:
            await asyncio.sleep(self.delay)
            await self.recorder.save_usage(Usage(invocation_id=uuid4(), run_id=self.recorder.run_id,
                span_id=span.span_id, model="fixture", deployment="fixture", status="success",
                input_tokens=2, output_tokens=1))
        if self.stage == "interpreter":
            return IntentAssessment(decision="PROCEED", intent="total", knowledge_needs=("amount",), reason="clear")
        if self.stage == "planner":
            return Plan(decision="PROCEED", sql="SELECT 2" if self.calls == 1 else "SELECT 5", reason="fixture")
        verdict = "REVISE" if self.calls == 1 else "ACCEPT"
        return Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE",
            "evidence": "fixture"} for d in DIMENSIONS), verdict=verdict, reason="fixture", evidence="fixture",
            correction="Correct total" if verdict == "REVISE" else None, missing_knowledge=(),
            requirements=({"requirement": "total", "status": "UNMET" if verdict == "REVISE" else "SUPPORTED",
                           "evidence": "fixture"},))


async def exercise(engine_name, deadline_seconds, first_delay=.04, model_delay=.07, store=None):
    store, transport = store or Store(), Transport(first_delay)
    agents = tuple(Agent(name, model_delay) for name in ("interpreter", "planner", "validator"))

    class BaselineModel:
        async def invoke(self, request):
            await asyncio.sleep(model_delay)
            return SimpleNamespace(content=json.dumps({"action": "answer", "sql": "SELECT 5", "message": None}))

    kwargs = dict(store=store, model_factory=lambda *_: BaselineModel(),
                  retriever_factory=lambda recorder: Retriever(recorder, transport), executor=Executor(),
                  schema_by_target={"financial": "CREATE TABLE example (amount integer)"})
    def make_agents(recorder):
        for agent in agents:
            agent.recorder = recorder
        return agents

    engine = (BaselineEngine(**kwargs) if engine_name == "baseline" else
              ProposedEngine(**kwargs, agent_factory=make_agents))
    profile = ExecutionProfile(name="synthetic", version="2", model="fixture", max_clarification_turns=1,
        max_correction_attempts=2, sql_timeout_seconds=1, processing_timeout_seconds=deadline_seconds,
        knowledge_version="fixture", data_version="fixture", prompt_version="fixture")
    context = RunContext(run_id=uuid4(), owner_id="owner", engine=engine_name, target="financial",
                         original_question="total", profile=profile)
    if not isinstance(store, Store):
        await store.save_run(RunRecord(context=context, status=RunStatus.PROCESSING, created_at=datetime.now(UTC)))
    started = time.monotonic()
    deadline = asyncio.get_running_loop().time() + deadline_seconds
    token = run_deadline.set(deadline)
    try:
        try:
            async with asyncio.timeout_at(deadline):
                result = await engine.start(context)
        except TimeoutError:
            result = None
    finally:
        run_deadline.reset(token)
    return result, store, transport, agents, time.monotonic() - started


def test_scaled_deadline_comparison_with_retry_and_correction():
    async def run():
        for name in ("baseline", "proposed"):
            short = await exercise(name, .6)
            long = await exercise(name, 1.2)
            assert long[0] is not None and long[0].status == RunStatus.COMPLETED
            assert long[2].calls == 2
            events = [event for span in long[1].spans.values() for event in span.events]
            assert [event.payload["status"] for event in events if event.name == "search_attempt"] == ["error", "success"]
            if name == "baseline":
                assert short[0] is not None and short[0].status == RunStatus.COMPLETED
            else:
                assert short[0] is None or short[0].status == RunStatus.FAILED
                assert long[3][1].calls == long[3][2].calls == 2
                assert len([event for event in events if event.name == "correction"]) == 1
                assert len(long[1].results) == 2
                assert len(long[1].usage) == 5
                assert all(usage.span_id in long[1].spans for usage in long[1].usage)
    asyncio.run(run())


def test_delayed_workflows_with_postgres():
    import pytest
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.persistence.store import Store as PostgresStore

    url = os.environ.get("WP01_TEST_DATABASE_URL")
    if not url:
        pytest.skip("isolated PostgreSQL required")
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        db = create_async_engine(url)
        try:
            store = PostgresStore(db)
            for name in ("baseline", "proposed"):
                result, _, transport, agents, _ = await exercise(name, 2, store=store)
                assert result.status == RunStatus.COMPLETED and result.result_reference is not None
                spans, usage = await store.get_evidence("owner", result.run_id)
                assert transport.calls == 2
                assert any(event.name == "search_attempt" for span in spans for event in span.events)
                if name == "proposed":
                    assert agents[1].calls == agents[2].calls == 2 and len(usage) == 5
                    assert any(event.name == "correction" for span in spans for event in span.events)
        finally:
            await db.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")
