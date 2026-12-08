"""Synthetic HTTP and PostgreSQL coverage for abandoning a clarification."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Header
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.routes import api_router
from app.application.run_manager import RunManager
from app.contracts.models import (
    Action, EngineResult, ExecutionProfile, ResponseContent, RunStatus, TraceSpan, Usage,
)
from app.persistence.store import Store


@pytest.mark.skipif(not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required")
def test_abandon_waiting_http_and_races(monkeypatch):
    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        db = create_async_engine(url)
        store = Store(db)
        profile = ExecutionProfile(
            name="test", version="1", model="fixture", max_clarification_turns=3,
            max_correction_attempts=1, sql_timeout_seconds=1, processing_timeout_seconds=5,
            knowledge_version="1", data_version="1", prompt_version="1",
        )
        gate = asyncio.Event()

        class Fixture:
            calls = 0

            async def start(self, context):
                self.calls += 1
                if context.original_question == "processing":
                    await gate.wait()
                if context.original_question == "completed":
                    return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                                        action=Action.REFUSE,
                                        response=ResponseContent(message="fixture refusal"))
                now, span_id = datetime.now(UTC), uuid4()
                await store.save_span(TraceSpan(
                    span_id=span_id, run_id=context.run_id, operation="fixture",
                    component="engine", status="success", started_at=now, ended_at=now,
                ))
                await store.save_usage(Usage(
                    invocation_id=uuid4(), run_id=context.run_id, span_id=span_id,
                    model="fixture", deployment="fixture", status="success",
                ))
                return EngineResult(run_id=context.run_id, status=RunStatus.WAITING,
                                    action=Action.CLARIFY,
                                    response=ResponseContent(message="Which period?"))

            async def resume(self, context):
                self.calls += 1
                if context.original_question == "race question":
                    await gate.wait()
                return EngineResult(run_id=context.run_id, status=RunStatus.WAITING,
                                    action=Action.CLARIFY,
                                    response=ResponseContent(message="Which category?"))

        fixtures = {name: Fixture() for name in ("baseline", "proposed")}
        manager = RunManager(store, fixtures, {"test": profile})

        async def owner(x_owner: str = Header(default="alice")):
            return x_owner

        app = FastAPI()
        app.include_router(api_router(manager, owner))
        await manager.open()
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://fixture") as client:
                async def wait(run_id, state):
                    async with asyncio.timeout(5):
                        while True:
                            response = await client.get(f"/api/runs/{run_id}")
                            if response.json()["status"] == state:
                                return response.json()
                            await asyncio.sleep(.01)

                async def start(engine, question="synthetic question"):
                    response = await client.post("/api/runs", json={
                        "engine": engine, "target": "financial", "question": question,
                        "profile": "test",
                    })
                    assert response.status_code == 202
                    run_id = response.json()["run_id"]
                    await wait(run_id, "WAITING")
                    return run_id

                from uuid import UUID

                for name, fixture in fixtures.items():
                    run_id = await start(name)
                    rid = UUID(run_id)
                    resumed = await client.post(f"/api/runs/{run_id}/clarifications",
                                                json={"reply": "synthetic reply"})
                    assert resumed.status_code == 202
                    await wait(run_id, "WAITING")
                    if name == "baseline":
                        await manager.close()
                        await manager.open()
                        assert (await client.get(f"/api/runs/{run_id}")).json()["status"] == "WAITING"
                    before_run = await store.get_run("alice", rid)
                    before_messages = await store.get_messages("alice", rid)
                    before_spans, before_usage = await store.get_evidence("alice", rid)
                    before_calls = fixture.calls
                    assert len(before_run.context.interactions) == 1
                    assert (await client.post(f"/api/runs/{run_id}/abandon",
                                              headers={"x-owner": "other"})).status_code == 404
                    if name == "baseline":
                        import app.application.run_manager as run_manager_module
                        original_transition = run_manager_module.transition

                        def fail_transition(*args, **kwargs):
                            raise RuntimeError("synthetic persistence failure")

                        monkeypatch.setattr(run_manager_module, "transition", fail_transition)
                        assert (await client.post(f"/api/runs/{run_id}/abandon")).status_code == 503
                        monkeypatch.setattr(run_manager_module, "transition", original_transition)
                        assert (await client.get(f"/api/runs/{run_id}")).json()["status"] == "WAITING"
                    replies = await asyncio.gather(*(
                        client.post(f"/api/runs/{run_id}/abandon") for _ in range(2)
                    ))
                    assert [r.status_code for r in replies] == [200, 200]
                    assert replies[0].json() == replies[1].json()
                    body = replies[0].json()
                    assert (body["status"], body["outcome_reason"], body["initial_action"],
                            body["terminal_action"], body["response"]) == (
                                "FAILED", "abandoned", "CLARIFY", None, None)
                    assert body["error"]["code"] == "abandoned"
                    assert (await client.post(f"/api/runs/{run_id}/clarifications",
                                              json={"reply": "late"})).status_code == 409
                    assert (await client.get(f"/api/runs/{run_id}/result")).status_code == 404
                    after_run = await store.get_run("alice", rid)
                    after_spans, after_usage = await store.get_evidence("alice", rid)
                    assert after_run.context == before_run.context
                    assert after_run.completed_at is not None
                    assert await store.get_messages("alice", rid) == before_messages
                    assert {s.span_id for s in after_spans} - {s.span_id for s in before_spans} == {
                        s.span_id for s in after_spans if s.operation == "run.transition"
                        and s.attributes["state"] == "FAILED"
                    }
                    assert after_usage == before_usage and fixture.calls == before_calls
                    evidence = (await client.get(f"/api/runs/{run_id}/evidence")).json()
                    assert evidence["durations"]["complete"] is True
                    assert len(evidence["usage"]) == 1

                    race_id = await start(name, "race question")
                    results = await asyncio.gather(
                        client.post(f"/api/runs/{race_id}/abandon"),
                        client.post(f"/api/runs/{race_id}/clarifications", json={"reply": "race"}),
                    )
                    assert [r.status_code for r in results] in ([200, 409], [409, 202])
                    if results[0].status_code == 200:
                        assert (await client.get(f"/api/runs/{race_id}")).json()["status"] == "FAILED"
                    resume_first = await start(name, "race question")
                    assert (await client.post(f"/api/runs/{resume_first}/clarifications",
                                              json={"reply": "race"})).status_code == 202
                    await wait(resume_first, "PROCESSING")
                    assert (await client.post(f"/api/runs/{resume_first}/abandon")).status_code == 409
                assert (await client.post(f"/api/runs/{uuid4()}/abandon")).status_code == 404
                for question, state in (("processing", "PROCESSING"), ("completed", "COMPLETED")):
                    response = await client.post("/api/runs", json={
                        "engine": "proposed", "target": "financial", "question": question,
                        "profile": "test",
                    })
                    run_id = response.json()["run_id"]
                    await wait(run_id, state)
                    assert (await client.post(f"/api/runs/{run_id}/abandon")).status_code == 409
        finally:
            gate.set()
            await manager.close()
            await db.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")
