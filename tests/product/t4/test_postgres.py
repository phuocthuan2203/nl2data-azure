"""Run only against a backed-up, disposable PostgreSQL database."""
import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.contracts.models import TraceSpan, Usage
from app.persistence.schema import Run, Span, UsageRow
from app.product.admin.cost import Price
from app.product.admin.schema import PriceRecord
from app.product.admin.service import AdminService
from app.product.contracts import AccountStatus, Principal, Role
from app.product.schema import Admission, AuditEvent, Settings, User

URL = os.environ.get("T4_DISPOSABLE_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Backed-up disposable PostgreSQL required")


def test_postgres_management_evidence_and_aggregation(monkeypatch):
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", URL)
    command.upgrade(config, "0030_admin")

    async def exercise():
        engine = create_async_engine(URL)
        svc = AdminService(engine, {"sql", "graph"})
        now = datetime.now(UTC)
        admin_id, user_id, run_id = uuid4(), uuid4(), uuid4()
        admin = Principal(admin_id, Role.ADMIN, AccountStatus.ACTIVE)
        async with svc.sessions.begin() as session:
            session.add_all([User(id=admin_id, provider="google", subject="admin", role="ADMIN",
                                  status="ACTIVE", credits=30, created_at=now),
                             User(id=user_id, provider="google", subject="user", role="USER",
                                  status="ACTIVE", credits=5, created_at=now)])
            await session.flush()
            session.add(Settings(id=1, admission_enabled=True, bootstrap_user_id=admin_id))
        assert (await svc.change_user(admin, user_id, credit_delta=3))["credits"] == 8
        await asyncio.gather(*(svc.change_user(admin, user_id, credit_delta=1) for _ in range(5)))
        import app.product.admin.service as admin_service
        original_audit = admin_service._audit
        def fail_audit(*args, **kwargs):
            raise RuntimeError("synthetic audit failure")
        monkeypatch.setattr(admin_service, "_audit", fail_audit)
        with pytest.raises(RuntimeError):
            await svc.change_user(admin, user_id, credits=100)
        monkeypatch.setattr(admin_service, "_audit", original_audit)
        with pytest.raises(HTTPException):
            await svc.change_user(admin, admin_id, role="USER")
        with pytest.raises(HTTPException):
            await svc.change_user(admin, user_id, credit_delta=-14)
        settings = await svc.change_settings(admin, initial_credits=12, enabled_engines=["sql"])
        assert settings["initial_credits"] == 12
        with pytest.raises(HTTPException):
            await svc.change_settings(admin, enabled_engines=["invalid"])
        async with svc.sessions() as session:
            assert await session.scalar(select(func.count()).select_from(AuditEvent)) == 7
            assert (await session.get(User, user_id)).credits == 13
        effective = now - timedelta(days=1)
        p = Price(provider="azure", model="fixture", deployment="fixture", category="chat",
                  currency="USD", billing_unit_tokens=1000, input_rate=Decimal("2"),
                  output_rate=Decimal("4"), cached_input_rate=Decimal("1"),
                  source="https://example.com/prices", version="synthetic-1", effective_at=effective,
                  region="fixture", deployment_type="fixture")
        await svc.add_price(admin, p)
        from dataclasses import replace
        with pytest.raises(HTTPException) as historical:
            await svc.add_price(admin, replace(p, version="retroactive-revision"))
        assert historical.value.status_code == 409
        stamp = now + timedelta(days=2)
        context = {"run_id": str(run_id), "owner_id": str(user_id), "engine": "sql", "target": "x",
                   "original_question": "fixture", "profile": {"name": "x", "version": "1", "model": "m",
                   "max_clarification_turns": 1, "max_correction_attempts": 1,
                   "sql_timeout_seconds": 1, "processing_timeout_seconds": 1,
                   "knowledge_version": "1", "data_version": "1", "prompt_version": "1"}}
        span = TraceSpan(span_id=uuid4(), run_id=run_id, operation="model.invoke", component="llm",
                         status="success", started_at=stamp, ended_at=stamp, attributes={"kind": "chat"})
        usage = Usage(invocation_id=uuid4(), run_id=run_id, span_id=span.span_id, model="fixture",
                      deployment="fixture", status="success", input_tokens=100, output_tokens=10,
                      cached_tokens=20)
        async with svc.sessions.begin() as session:
            session.add(Run(run_id=run_id, owner_id=str(user_id), status="COMPLETED", context=context,
                            terminal_action="REFUSE", created_at=stamp, completed_at=stamp))
            await session.flush()
            session.add(Admission(user_id=user_id, key="synthetic", request_hash="0" * 64, run_id=run_id))
            session.add(Span(span_id=span.span_id, run_id=run_id, data=span.model_dump(mode="json")))
            await session.flush()
            session.add(UsageRow(invocation_id=usage.invocation_id, run_id=run_id, span_id=span.span_id,
                                 data=usage.model_dump(mode="json")))
        owner = Principal(user_id, Role.USER, AccountStatus.ACTIVE)
        assert (await svc.run_detail(owner, run_id, owner_only=True))["run"]["run_id"] == str(run_id)
        with pytest.raises(HTTPException) as denied:
            await svc.run_detail(admin, run_id, owner_only=True)
        assert denied.value.status_code == 404
        detail = await svc.run_detail(admin, run_id)
        assert detail["run"]["outcome"] == "refused"
        assert detail["cost"]["known_subtotal_usd"] == Decimal("0.22")
        assert detail["cost"]["provenance"][0]["version"] == "synthetic-1"
        overview = await svc.overview(admin)
        assert overview["questions"] == 1 and overview["outcomes"] == {"refused": 1}
        assert overview["dependency_health"]["chat"]["status"] == "success"
        assert overview["dependency_health"]["sql"]["status"] == "unknown"
        assert overview["cost"]["known_subtotal_usd"] == detail["cost"]["known_subtotal_usd"]
        assert (await svc.runs(admin, outcome="refused"))["total"] == 1
        assert (await svc.runs(admin, outcome="answer"))["total"] == 0
        grouped = await svc.costs(admin, group_by="engine")
        assert grouped["items"][0]["cost"]["known_subtotal_usd"] == Decimal("0.22")
        for grouping in ("day", "user"):
            groups = await svc.costs(admin, group_by=grouping)
            assert groups["items"][0]["cost"]["known_subtotal_usd"] == Decimal("0.22")
        categories = await svc.costs(admin, group_by="category")
        assert sum(item["cost"]["known_subtotal_usd"] for item in categories["items"]) == Decimal("0.22")
        async with svc.sessions() as session:
            assert (await session.get(PriceRecord, "synthetic-1")).region == "fixture"
        await svc.change_user(admin, user_id, role="ADMIN")
        second_admin = Principal(user_id, Role.ADMIN, AccountStatus.ACTIVE)
        results = await asyncio.gather(svc.change_user(admin, admin_id, role="USER"),
                                       svc.change_user(second_admin, user_id, role="USER"),
                                       return_exceptions=True)
        assert sum(isinstance(result, HTTPException) for result in results) == 1
        async with svc.sessions() as session:
            assert await session.scalar(select(func.count()).select_from(User).where(
                User.role == "ADMIN", User.status == "ACTIVE")) == 1
        await engine.dispose()

    asyncio.run(exercise())
