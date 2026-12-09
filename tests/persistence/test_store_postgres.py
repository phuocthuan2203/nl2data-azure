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


@pytest.mark.skipif(not os.environ.get("WP01_TEST_DATABASE_URL"), reason="isolated PostgreSQL required")
def test_legacy_json_evidence_remains_unknown():
    from app.application.run_manager import RunManager
    from app.persistence.schema import UsageRow

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def exercise():
        engine = create_async_engine(url)
        store = Store(engine)
        now, run_id, span_id = datetime.now(UTC), uuid4(), uuid4()
        profile = ExecutionProfile(name="test", version="1", model="fixture",
            max_clarification_turns=1, max_correction_attempts=0, sql_timeout_seconds=1,
            processing_timeout_seconds=3, knowledge_version="1", data_version="1", prompt_version="1")
        context = RunContext(run_id=run_id, owner_id="owner", engine="fixture",
                             target="financial", original_question="synthetic", profile=profile)
        await store.save_run(RunRecord(context=context, status=RunStatus.PROCESSING,
                                       created_at=now))
        await store.save_span(TraceSpan(span_id=span_id, run_id=run_id, operation="model.invoke",
            component="llm", status="success", started_at=now, ended_at=now,
            attributes={"kind": "embedding"}))
        old_usage = Usage(invocation_id=uuid4(), run_id=run_id, span_id=span_id, model="m",
                          deployment="d", status="success", input_tokens=5)
        payload = old_usage.model_dump(mode="json", exclude={"embedding_input_items"})
        async with store.sessions.begin() as session:
            session.add(UsageRow(invocation_id=old_usage.invocation_id, run_id=run_id,
                                 span_id=span_id, data=payload))
        await store.save_usage(old_usage)
        with pytest.raises(ValueError, match="identity"):
            await store.save_usage(old_usage.model_copy(update={"embedding_input_items": 1}))
        await store.save_run(RunRecord(context=context, status=RunStatus.COMPLETED,
                                       created_at=now, completed_at=now))
        evidence = await RunManager(store, {}, {}).evidence("owner", run_id)
        assert evidence.usage[0].embedding_input_items is None
        assert evidence.usage_summary.embedding_attempted_items is None
        assert evidence.usage_summary.unknown_embedding_item_attempts == 1
        assert evidence.durations.processing_seconds is None and not evidence.durations.complete
        await engine.dispose()

    try:
        asyncio.run(exercise())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(not os.environ.get("WP01_TEST_DATABASE_URL"), reason="isolated PostgreSQL required")
def test_concurrent_search_evidence_and_cancellation():
    from app.integrations.search.adapter import _EvidenceTransport
    from app.observability.recorder import EvidenceRecorder

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def exercise():
        db = create_async_engine(url)
        store, run_id = Store(db), uuid4()
        profile = ExecutionProfile(name="test", version="1", model="fixture",
            max_clarification_turns=1, max_correction_attempts=0, sql_timeout_seconds=1,
            processing_timeout_seconds=3, knowledge_version="1", data_version="1", prompt_version="1")
        context = RunContext(run_id=run_id, owner_id="owner", engine="fixture", target="financial",
                             original_question="synthetic", profile=profile)
        await store.save_run(RunRecord(context=context, status=RunStatus.QUEUED, created_at=datetime.now(UTC)))
        recorder, gate, entered = EvidenceRecorder(store, run_id), asyncio.Event(), asyncio.Event()

        class Transport:
            async def search(self, body):
                if body["mode"] == "cancel":
                    entered.set()
                    await gate.wait()
                if body["mode"] == "fail":
                    raise ValueError("private detail")
                return {"value": []}

        wrapper = _EvidenceTransport(Transport(), recorder, None)
        tasks = [asyncio.create_task(wrapper.search({"mode": "ok"})) for _ in range(12)]
        tasks.append(asyncio.create_task(wrapper.search({"mode": "fail"})))
        cancelled = asyncio.create_task(wrapper.search({"mode": "cancel"}))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            cancelled.cancel()
            outcomes = await asyncio.gather(*tasks, cancelled, return_exceptions=True)
            assert sum(isinstance(result, ValueError) for result in outcomes) == 1
            assert isinstance(outcomes[-1], asyncio.CancelledError)
            spans, _ = await store.get_evidence("owner", run_id)
            assert len(spans) == 14
            assert sum(span.status == "success" for span in spans) == 12
            assert sum(span.error is not None and span.error.code == "cancelled" for span in spans) == 1
            assert "private detail" not in "".join(span.model_dump_json() for span in spans)
        finally:
            gate.set()
            await db.dispose()

    try:
        asyncio.run(exercise())
    finally:
        command.downgrade(config, "base")
