"""Application persistence acceptance against an explicitly supplied PostgreSQL database."""

import asyncio
import os
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import create_async_engine

from app.contracts.models import (
    Column,
    ExecutionProfile,
    ExecutionStatus,
    MessageRecord,
    QueryResult,
    ResultRecord,
    RunContext,
    RunRecord,
    RunStatus,
    SqlOutcome,
    TraceSpan,
    Usage,
)
from app.contracts.typed_values import decode_value, encode_value
from app.persistence.store import Store


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_migration_and_round_trip():
    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test", "tests require a dedicated wp01_test database"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine
    from app.persistence.schema import Base

    sync_engine = create_engine(url)
    with sync_engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    sync_engine.dispose()

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        run_id, span_id, result_id = uuid4(), uuid4(), uuid4()
        profile = ExecutionProfile(
            name="interactive",
            version="1",
            model="fixture",
            max_clarification_turns=3,
            max_correction_attempts=2,
            sql_timeout_seconds=2,
            processing_timeout_seconds=10,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )
        context = RunContext(
            run_id=run_id,
            owner_id="owner",
            engine="fixture",
            target="financial",
            original_question="question",
            profile=profile,
        )
        await store.save_run(
            RunRecord(context=context, status=RunStatus.QUEUED, created_at=datetime.now(UTC))
        )
        span = TraceSpan(
            span_id=span_id,
            run_id=run_id,
            operation="model",
            component="test",
            status="ok",
            started_at=datetime.now(UTC),
        )
        message = MessageRecord(
            message_id=uuid4(),
            run_id=run_id,
            role="user",
            content="question",
            created_at=datetime.now(UTC),
        )
        await store.save_message(message)
        assert await store.get_messages("owner", run_id) == [message]
        with pytest.raises(LookupError):
            await store.get_messages("other", run_id)
        await store.save_span(span)
        usage = Usage(
            invocation_id=uuid4(),
            run_id=run_id,
            span_id=span_id,
            model="fixture",
            deployment="fixture",
            status="ok",
            estimated_cost=Decimal("0.001"),
        )
        await store.save_usage(usage)
        values = [Decimal("123.4500"), date(2024, 1, 2), datetime(2024, 1, 2, tzinfo=UTC), None]
        row = tuple(encode_value(value) for value in values)
        query = QueryResult(
            columns=tuple(Column(name=str(i), database_type="test") for i in range(4)),
            rows=(row, row),
            row_count=2,
            is_complete=True,
        )
        record = ResultRecord(
            result_id=result_id,
            run_id=run_id,
            candidate_id=uuid4(),
            sql="SELECT 1",
            outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=query),
            is_final_candidate=True,
            is_selected=True,
            is_delivered=True,
        )
        await store.save_result(record.model_copy(update={"is_delivered": False}), span_id=span_id)
        await store.save_result(record)
        assert (await store.get_run("owner", run_id)).context == context
        with pytest.raises(ValueError, match="cannot change"):
            await store.save_run(
                RunRecord(
                    context=context.model_copy(update={"target": "other"}),
                    status=RunStatus.QUEUED,
                    created_at=datetime.now(UTC),
                )
            )
        assert await store.get_run("other", run_id) is None
        assert await store.get_result("other", run_id, result_id) is None
        retrieved = await store.get_result("owner", run_id, result_id)
        assert retrieved == record
        assert [decode_value(cell) for cell in retrieved.outcome.result.rows[0]] == values
        assert retrieved.outcome.result.rows[0] == retrieved.outcome.result.rows[1]
        spans, usages = await store.get_evidence("owner", run_id)
        assert spans == [span] and usages == [usage]
        assert usages[0].input_tokens is None
        with pytest.raises(LookupError):
            await store.get_evidence("other", run_id)
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")
