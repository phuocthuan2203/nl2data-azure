"""A late engine write must not change a terminal run."""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.contracts.models import ExecutionStatus, ResultRecord, SqlOutcome
from app.persistence.schema import Run
from app.persistence.store import Store


def test_terminal_run_rejects_late_candidate():
    async def run():
        class Sessions:
            def __init__(self):
                self.writes = []

            @asynccontextmanager
            async def begin(self):
                yield self

            async def scalar(self, query):
                if query.column_descriptions[0]["entity"] is Run:
                    return SimpleNamespace(status="FAILED")
                return None

            def add(self, value):
                self.writes.append(value)

        sessions = Sessions()
        store = Store.__new__(Store)
        store.sessions = sessions
        record = ResultRecord(result_id=uuid4(), run_id=uuid4(), candidate_id=uuid4(),
            sql="SELECT 1", outcome=SqlOutcome(status=ExecutionStatus.EXECUTION_ERROR),
            is_final_candidate=False, is_selected=False, is_delivered=False)
        with pytest.raises(ValueError, match="terminal"):
            await store.save_result(record)
        assert not sessions.writes

    asyncio.run(run())
