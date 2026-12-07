"""HTTP and rendered UI acceptance using a dedicated PostgreSQL database."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.routes import api_router
from app.application.run_manager import RunManager
from app.contracts.models import (
    Action,
    Column,
    EngineResult,
    ErrorInfo,
    ExecutionProfile,
    ExecutionStatus,
    QueryResult,
    ResponseContent,
    ResultRecord,
    RunStatus,
    SqlOutcome,
    TraceSpan,
    Usage,
)
from app.contracts.typed_values import encode_value
from app.persistence.store import Store
from app.web.routes import web_router

URL = os.environ.get("WP08_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="dedicated PostgreSQL test URL required")


def test_http_and_web_lifecycle():
    assert URL.rsplit("/", 1)[-1] == "wp08_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", URL)
    command.upgrade(config, "head")
    db = create_async_engine(URL)
    store = Store(db)
    profile = ExecutionProfile(
        name="interactive",
        version="1",
        model="fixture",
        max_clarification_turns=3,
        max_correction_attempts=2,
        sql_timeout_seconds=1,
        processing_timeout_seconds=10,
        knowledge_version="1",
        data_version="1",
        prompt_version="1",
    )

    class Fixture:
        async def start(self, context):
            if context.original_question in {"clarify", "multi"}:
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.WAITING,
                    action=Action.CLARIFY,
                    response=ResponseContent(message="Which year?"),
                )
            if context.original_question == "refuse":
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.COMPLETED,
                    action=Action.REFUSE,
                    response=ResponseContent(message="Cannot answer"),
                )
            if context.original_question == "fail":
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.FAILED,
                    outcome_reason="fixture_failure",
                    error=ErrorInfo(code="fixture", message="Processing failed", stage="fixture"),
                )
            return await self.answer(context)

        async def resume(self, context):
            assert context.interactions[-1].reply == "2024"
            if context.original_question == "multi" and len(context.interactions) == 1:
                return EngineResult(run_id=context.run_id, status=RunStatus.WAITING,
                                    action=Action.CLARIFY,
                                    response=ResponseContent(message="Which quarter?"))
            return await self.answer(context)

        async def answer(self, context):
            span_id, result_id = uuid4(), uuid4()
            await store.save_span(
                TraceSpan(
                    span_id=span_id,
                    run_id=context.run_id,
                    operation="fixture",
                    component="engine",
                    status="ok",
                    started_at=datetime.now(UTC),
                )
            )
            await store.save_usage(
                Usage(
                    invocation_id=uuid4(),
                    run_id=context.run_id,
                    span_id=span_id,
                    model="fixture",
                    deployment="fixture",
                    status="ok",
                    estimated_cost=Decimal("0.01"),
                )
            )
            count = 1 if context.original_question == "scalar" else 105
            result = QueryResult(
                columns=(Column(name="amount", database_type="numeric"),),
                rows=tuple((encode_value(Decimal(f"{i}.50")),) for i in range(count)),
                row_count=count,
                is_complete=True,
            )
            await store.save_result(
                ResultRecord(
                    result_id=result_id,
                    run_id=context.run_id,
                    candidate_id=uuid4(),
                    sql="SELECT amount",
                    outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=result),
                    is_final_candidate=True,
                    is_selected=True,
                    is_delivered=True,
                )
            )
            return EngineResult(
                run_id=context.run_id,
                status=RunStatus.COMPLETED,
                action=Action.ANSWER,
                response=ResponseContent(message="Answer", delivered_result_id=result_id),
                result_reference=result_id,
            )

    manager = RunManager(store, {"fixture": Fixture()}, {"interactive": profile})

    async def owner(x_test_owner: str = Header(default="alice")):
        return x_test_owner

    @asynccontextmanager
    async def lifespan(app):
        await manager.open()
        try:
            yield
        finally:
            await manager.close()
            await db.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(api_router(manager, owner))
    app.include_router(
        web_router(
            manager, owner, engines=["fixture"], targets=["financial"], profiles=["interactive"]
        )
    )

    def wait(client, run_id, wanted):
        for _ in range(200):
            response = client.get(f"/api/runs/{run_id}")
            assert response.status_code == 200
            if response.json()["status"] == wanted:
                return response.json()
            time.sleep(0.025)
        pytest.fail(f"run did not reach {wanted}")

    def start(client, question):
        response = client.post(
            "/api/runs",
            json={
                "engine": "fixture",
                "target": "financial",
                "profile": "interactive",
                "question": question,
            },
        )
        assert response.status_code == 202
        return response.json()["run_id"]

    try:
        with TestClient(app) as client:
            assert 'name="question"' in client.get("/").text
            run_id = start(client, "answer")
            run = wait(client, run_id, "COMPLETED")
            assert run["initial_action"] == run["terminal_action"] == "ANSWER"
            data = client.get(f"/api/runs/{run_id}/result").json()["result"]
            assert data["row_count"] == 105 and data["is_complete"]
            assert data["rows"][104][0] == {"type": "decimal", "value": "104.50"}
            assert "104.50" in client.get(f"/runs/{run_id}?page=3").text
            assert "Next" in client.get(f"/runs/{run_id}").text
            assert "fixture" in client.get(f"/runs/{run_id}/evidence").text
            evidence = client.get(f"/api/runs/{run_id}/evidence").json()
            from app.contracts.models import EvidenceView
            parsed = EvidenceView.model_validate(evidence)
            assert parsed.run_id and parsed.owner_id == "alice"
            legacy = {key: value for key, value in evidence.items()
                      if key not in {"usage_summary", "durations"}}
            assert EvidenceView.model_validate(legacy).usage_summary is None
            assert len(evidence["usage"]) == 1
            assert evidence["usage"][0]["embedding_input_items"] is None
            assert evidence["usage_summary"]["unknown_kind_attempts"] == 1
            assert evidence["usage_summary"]["input_tokens"] is None
            assert evidence["durations"]["complete"] is True
            assert abs(sum(evidence["durations"][key] for key in (
                "processing_seconds", "clarification_wait_seconds", "queue_wait_seconds"))
                - evidence["elapsed_seconds"]) < 0.001
            scalar = start(client, "scalar")
            wait(client, scalar, "COMPLETED")
            assert "0.50" in client.get(f"/runs/{scalar}").text
            for path in (
                f"/api/runs/{run_id}",
                f"/api/runs/{run_id}/result",
                f"/api/runs/{run_id}/evidence",
                f"/runs/{run_id}",
                f"/runs/{run_id}/evidence",
            ):
                assert client.get(path, headers={"x-test-owner": "bob"}).status_code == 404
            clarification = start(client, "clarify")
            assert wait(client, clarification, "WAITING")["initial_action"] == "CLARIFY"
            assert "Which year?" in client.get(f"/runs/{clarification}").text
            assert (
                client.post(
                    f"/api/runs/{clarification}/clarifications",
                    json={"reply": "2024"},
                    headers={"x-test-owner": "bob"},
                ).status_code
                == 404
            )
            def reply():
                return client.post(
                    f"/api/runs/{clarification}/clarifications", json={"reply": "2024"}
                ).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                assert sorted(pool.map(lambda _: reply(), range(2))) == [202, 409]
            assert wait(client, clarification, "COMPLETED")["terminal_action"] == "ANSWER"
            multi = start(client, "multi")
            wait(client, multi, "WAITING")
            for _ in range(2):
                assert client.post(f"/api/runs/{multi}/clarifications",
                                   json={"reply": "2024"}).status_code == 202
                wait(client, multi, "WAITING" if _ == 0 else "COMPLETED")
            evidence = client.get(f"/api/runs/{multi}/evidence").json()
            assert evidence["durations"]["complete"] is True
            assert abs(sum(evidence["durations"][key] for key in (
                "processing_seconds", "clarification_wait_seconds", "queue_wait_seconds"))
                - evidence["elapsed_seconds"]) < 0.001
            assert all(span["operation"] != "run.transition" for span in evidence["spans"])
            refusal = start(client, "refuse")
            assert wait(client, refusal, "COMPLETED")["terminal_action"] == "REFUSE"
            assert "Cannot answer" in client.get(f"/runs/{refusal}").text
            failed = start(client, "fail")
            assert wait(client, failed, "FAILED")["outcome_reason"] == "fixture_failure"
            assert "Processing failed" in client.get(f"/runs/{failed}").text
            response = client.post(
                "/runs",
                data={
                    "engine": "fixture",
                    "target": "financial",
                    "profile": "interactive",
                    "question": "answer",
                },
                follow_redirects=False,
            )
            assert response.status_code == 303
            assert client.get(response.headers["location"]).status_code == 200
    finally:
        command.downgrade(config, "base")
