"""Local synthetic demonstration; never use as a production engine."""

import asyncio
import os
from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import uuid4

from fastapi import FastAPI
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
)
from app.contracts.typed_values import encode_value
from app.persistence.store import Store
from app.web.routes import web_router


class DemoEngine:
    """Deterministic synthetic data for the local demonstration only."""

    def __init__(self, store):
        self.store = store

    async def start(self, context):
        question = context.original_question.strip().lower()
        if question == "slow":
            await asyncio.sleep(4)
        if question == "clarify":
            return EngineResult(
                run_id=context.run_id,
                status=RunStatus.WAITING,
                action=Action.CLARIFY,
                response=ResponseContent(message="Which year?"),
            )
        if question == "refuse":
            return EngineResult(
                run_id=context.run_id,
                status=RunStatus.COMPLETED,
                action=Action.REFUSE,
                response=ResponseContent(message="This request is outside the fixture's scope."),
            )
        if question == "fail":
            return EngineResult(
                run_id=context.run_id,
                status=RunStatus.FAILED,
                outcome_reason="fixture_failure",
                error=ErrorInfo(
                    code="fixture_failure",
                    message="The fixture deliberately failed.",
                    stage="fixture",
                ),
            )
        return await self.answer(context)

    async def resume(self, context):
        return await self.answer(context)

    async def answer(self, context):
        result_id = uuid4()
        result = QueryResult(
            columns=(Column(name="amount", database_type="numeric"),),
            rows=tuple((encode_value(Decimal(f"{i}.50")),) for i in range(105)),
            row_count=105,
            is_complete=True,
        )
        await self.store.save_result(
            ResultRecord(
                result_id=result_id,
                run_id=context.run_id,
                candidate_id=uuid4(),
                sql="SELECT synthetic_amount",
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
            response=ResponseContent(message="Synthetic result", delivered_result_id=result_id),
            result_reference=result_id,
        )


def create_demo_app() -> FastAPI:
    """Use a migrated disposable local Application DB supplied by the operator."""
    db = create_async_engine(os.environ["WP08_DEMO_DATABASE_URL"])
    store = Store(db)
    profile = ExecutionProfile(
        name="interactive",
        version="fixture",
        model="fixture",
        max_clarification_turns=3,
        max_correction_attempts=2,
        sql_timeout_seconds=1,
        processing_timeout_seconds=10,
        knowledge_version="fixture",
        data_version="fixture",
        prompt_version="fixture",
    )
    manager = RunManager(store, {"fixture": DemoEngine(store)}, {"interactive": profile})

    async def development_owner():
        return "local-development"

    @asynccontextmanager
    async def lifespan(app):
        await manager.open()
        try:
            yield
        finally:
            await manager.close()
            await db.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(api_router(manager, development_owner))
    app.include_router(
        web_router(
            manager,
            development_owner,
            engines=["fixture"],
            targets=["financial"],
            profiles=["interactive"],
        )
    )
    return app
