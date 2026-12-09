"""Integration checks against an explicitly designated disposable PostgreSQL database."""

import asyncio
import copy
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import Action, EngineResult, ExecutionProfile, ResponseContent, RunStatus, StartRequest
from app.persistence.schema import Message, Run, Span
from app.persistence.store import Store
from app.product.admission.service import (AdmissionClosed, IdempotencyConflict, InsufficientCredits, ProductAdmission)
from app.product.admin.schema import AdminSettings
from app.product.contracts import AccountStatus, Principal, Role
from app.product.history.service import history
from app.product.schema import Admission, Settings, User

URL = os.environ.get("T2_DISPOSABLE_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="disposable PostgreSQL URL required")


def test_transactions_and_lifecycle(monkeypatch):
    assert URL.rsplit("/", 1)[-1] == "t2_test"

    async def run():
        engine = create_async_engine(URL)
        store = Store(engine)
        user_id, other_id = uuid4(), uuid4()
        principal = Principal(user_id, Role.USER, AccountStatus.ACTIVE)
        other = Principal(other_id, Role.USER, AccountStatus.ACTIVE)
        async with store.sessions.begin() as session:
            session.add_all([Settings(id=1, admission_enabled=True),
                             AdminSettings(id=1, initial_credits=30, enabled_engines=["fixture"]),
                             User(id=user_id, provider="google", subject=str(user_id), role="USER",
                                  status="ACTIVE", credits=1, created_at=datetime.now(UTC)),
                             User(id=other_id, provider="google", subject=str(other_id), role="USER",
                                  status="ACTIVE", credits=5, created_at=datetime.now(UTC))])
        profile = ExecutionProfile(name="test", version="1", model="test", max_clarification_turns=1,
                                   max_correction_attempts=1, sql_timeout_seconds=1,
                                   processing_timeout_seconds=5, knowledge_version="1", data_version="1",
                                   prompt_version="1")
        class Fixture:
            async def start(self, context):
                assert not context.interactions
                return EngineResult(run_id=context.run_id, status=RunStatus.WAITING,
                                    action=Action.CLARIFY, response=ResponseContent(message="Which?"))
            async def resume(self, context):
                assert len(context.interactions) == 1
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                                    action=Action.REFUSE, response=ResponseContent(message="No"))
        manager = RunManager(store, {"fixture": Fixture()}, {"test": profile})
        await manager.open()
        service = ProductAdmission(manager)
        second_manager = copy.copy(manager)
        second_manager.admission = asyncio.Lock()
        second_service = ProductAdmission(second_manager)
        request = StartRequest(engine="fixture", target="financial", question="Question?", profile="test")
        try:
            # Force failure after the run flush: the entire transaction must roll back.
            import app.product.admission.service as module
            original = module.transition
            def fail(*args, **kwargs):
                raise RuntimeError("injected failure")
            monkeypatch.setattr(module, "transition", fail)
            with pytest.raises(RuntimeError, match="injected"):
                await service.admit(principal, request, "rollback")
            monkeypatch.setattr(module, "transition", original)
            async with store.sessions() as session:
                assert await session.scalar(select(User.credits).where(User.id == user_id)) == 1
                for table in (Run, Message, Span, Admission):
                    assert await session.scalar(select(func.count()).select_from(table)) == 0
            results = await asyncio.gather(service.admit(principal, request, "one"),
                                           second_service.admit(principal, request, "two"), return_exceptions=True)
            views = [v for v in results if not isinstance(v, Exception)]
            assert len(views) == 1 and sum(isinstance(v, InsufficientCredits) for v in results) == 1
            key = "one" if not isinstance(results[0], Exception) else "two"
            view = views[0]
            duplicate = await asyncio.gather(*((service if i % 2 else second_service).admit(principal, request, key) for i in range(4)))
            assert all(item.run_id == view.run_id for item in duplicate)
            with pytest.raises(IdempotencyConflict):
                await service.admit(principal, request.model_copy(update={"question": "different"}), key)
            async with asyncio.timeout(5):
                while (await manager.poll(principal.owner_id, view.run_id)).status != RunStatus.WAITING:
                    await asyncio.sleep(.01)
            for operation in (manager.poll, manager.result, manager.evidence, manager.abandon):
                with pytest.raises(LookupError):
                    await operation(other.owner_id, view.run_id)
            with pytest.raises(LookupError):
                await manager.resume(other.owner_id, view.run_id, "answer")
            assert not (await history(store.sessions, other))["items"]
            assert (await history(store.sessions, principal, 1))["items"][0]["run_id"] == view.run_id
            await manager.resume(principal.owner_id, view.run_id, "answer")
            async with asyncio.timeout(5):
                while (await manager.poll(principal.owner_id, view.run_id)).status != RunStatus.COMPLETED:
                    await asyncio.sleep(.01)
            async with store.sessions() as session:
                assert await session.scalar(select(User.credits).where(User.id == user_id)) == 0
                assert await session.scalar(select(func.count()).select_from(Admission)) == 1
            from fastapi import FastAPI
            from httpx import ASGITransport, AsyncClient
            from app.product.admission.routes import product_runs_router
            app = FastAPI()
            app.include_router(product_runs_router(service, manager, lambda: principal))
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/api/runs", json=request.model_dump(),
                                             headers={"Idempotency-Key": key})
                assert response.status_code == 202
                assert response.json()["run_id"] == str(view.run_id)
                assert response.headers["X-Credits-Remaining"] == "0"
                assert (await client.get("/api/runs/engines")).json()["engines"] == ["fixture"]
                assert (await client.get("/api/runs", params={"limit": 1})).status_code == 200
                assert (await client.get(f"/api/runs/{view.run_id}/evidence")).status_code == 200
                assert (await client.post("/api/runs", json=request.model_dump())).status_code == 422
            # Five separate admissions never inherit each other's interactions.
            five = await asyncio.gather(*(service.admit(other, request, f"five-{i}") for i in range(5)))
            assert len({item.run_id for item in five}) == 5
            page = await history(store.sessions, other, 2)
            assert len(page["items"]) == 2 and page["next_offset"] == 2
            second = await history(store.sessions, other, 2, page["next_offset"])
            assert not ({item["run_id"] for item in page["items"]} &
                        {item["run_id"] for item in second["items"]})
            async with store.sessions.begin() as session:
                settings = await session.get(Settings, 1)
                settings.admission_enabled = False
            with pytest.raises(AdmissionClosed):
                await service.admit(other, request, "closed")
            # A persisted disable overrides a stale active principal.
            async with store.sessions.begin() as session:
                (await session.get(Settings, 1)).admission_enabled = True
                (await session.get(User, other_id)).status = "DISABLED"
            from fastapi import HTTPException
            with pytest.raises(HTTPException) as denied:
                await service.admit(other, request, "disabled")
            assert denied.value.status_code == 403
        finally:
            await manager.close()
            await engine.dispose()
    asyncio.run(run())
