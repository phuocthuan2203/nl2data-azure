"""Synthetic run-manager deadline behavior without a database or providers."""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

from app.application.run_manager import RunManager
from app.contracts.models import (Action, EngineResult, ExecutionProfile, ResponseContent,
                                  RunContext, RunStatus)


def test_expired_deadline_cannot_commit_late_success():
    async def run():
        run_id = uuid4()
        profile = ExecutionProfile(name="fixture", version="2", model="fixture",
            max_clarification_turns=1, max_correction_attempts=0, sql_timeout_seconds=1,
            processing_timeout_seconds=.02, knowledge_version="fixture", data_version="fixture",
            prompt_version="fixture")
        context = RunContext(run_id=run_id, owner_id="owner", engine="fixture", target="fixture",
                             original_question="fixture", profile=profile)
        row = SimpleNamespace(run_id=run_id, status=RunStatus.QUEUED,
            context=context.model_dump(mode="json"), initial_action=None, terminal_action=None)

        class Sessions:
            @asynccontextmanager
            async def begin(self):
                yield self

            async def scalar(self, query):
                return row

            def add(self, value):
                pass

        class Engine:
            async def start(self, context):
                try:
                    await asyncio.sleep(1)
                except asyncio.CancelledError:
                    pass
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                    action=Action.REFUSE, response=ResponseContent(message="late"))

        manager = RunManager(SimpleNamespace(sessions=Sessions()), {"fixture": Engine()}, {})
        await manager._execute(run_id)
        assert row.status == RunStatus.FAILED
        assert row.error["code"] == "TimeoutError"
        assert row.terminal_action is None

    asyncio.run(run())
