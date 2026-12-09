"""Application persistence acceptance against an explicitly supplied PostgreSQL database."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import create_async_engine

from app.contracts.models import (
    Column,
    ExecutionProfile,
    ExecutionStatus,
    QueryResult,
    ResultRecord,
    RunStatus,
    SqlOutcome,
    TraceSpan,
    Usage,
)
from app.contracts.typed_values import decode_value, encode_value
from app.persistence.store import Store


async def fixture_answer(store, context, message):
    from app.contracts.models import Action, EngineResult, ResponseContent

    result_id = uuid4()
    query = QueryResult(columns=(Column(name="value", database_type="int4"),),
                        rows=((encode_value(1),),), row_count=1, is_complete=True)
    await store.save_result(ResultRecord(result_id=result_id, run_id=context.run_id,
        candidate_id=uuid4(), sql="SELECT 1",
        outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=query),
        is_final_candidate=True, is_selected=True, is_delivered=False))
    return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED, action=Action.ANSWER,
        response=ResponseContent(message=message, delivered_result_id=result_id),
        result_reference=result_id)


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_manager_lifecycle_and_concurrency():
    from app.application.run_manager import InvalidTransition, RunManager
    from app.contracts.models import Action, EngineResult, ResponseContent, StartRequest

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test", "tests require a dedicated wp01_test database"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(
            name="test",
            version="1",
            model="test",
            max_clarification_turns=3,
            max_correction_attempts=2,
            sql_timeout_seconds=1,
            processing_timeout_seconds=10,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )
        gate = asyncio.Event()

        class Fixture:
            active = 0
            maximum = 0

            async def start(self, context):
                if context.original_question == "clarify":
                    await store.save_engine_state(context.run_id, {"step": "clarified"})
                    return EngineResult(
                        run_id=context.run_id,
                        status=RunStatus.WAITING,
                        action=Action.CLARIFY,
                        response=ResponseContent(message="Which one?"),
                    )
                self.active += 1
                self.maximum = max(self.maximum, self.active)
                try:
                    await gate.wait()
                finally:
                    self.active -= 1
                return await fixture_answer(store, context, context.original_question)

            async def resume(self, context):
                assert context.interactions[0].reply == "reply"
                assert context.engine_state_json == '{"step": "clarified"}'
                return await fixture_answer(store, context, "done")

        fixture = Fixture()
        manager = RunManager(store, {"fixture": fixture}, {"test": profile}, queue_capacity=20)
        await manager.open()
        competing = RunManager(store, {"fixture": fixture}, {"test": profile})
        with pytest.raises(RuntimeError, match="another run manager"):
            await competing.open()

        def request(question):
            return StartRequest(
                engine="fixture", target="financial", question=question, profile="test"
            )

        clarifying = await manager.start("owner", request("clarify"))

        async def wait_for(run_id, status):
            async with asyncio.timeout(5):
                while True:
                    view = await manager.poll("owner", run_id)
                    if view.status == status:
                        return view
                    await asyncio.sleep(0.01)

        await wait_for(clarifying.run_id, RunStatus.WAITING)
        runs = [await manager.start("owner", request(str(i))) for i in range(6)]
        async with asyncio.timeout(5):
            while fixture.active < 5:
                await asyncio.sleep(0.01)
        assert fixture.maximum == 5
        assert (await manager.poll("owner", runs[-1].run_id)).status == RunStatus.QUEUED
        with pytest.raises(LookupError):
            await manager.resume("other", clarifying.run_id, "reply")
        gate.set()
        await asyncio.gather(*(wait_for(item.run_id, RunStatus.COMPLETED) for item in runs))
        resumes = await asyncio.gather(
            manager.resume("owner", clarifying.run_id, "reply"),
            manager.resume("owner", clarifying.run_id, "reply"),
            return_exceptions=True,
        )
        assert sum(isinstance(x, InvalidTransition) for x in resumes) == 1
        view = await wait_for(clarifying.run_id, RunStatus.COMPLETED)
        assert view.initial_action == Action.CLARIFY and view.terminal_action == Action.ANSWER
        await manager.close()
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_restart_and_failure():
    from app.application.run_manager import RunManager
    from app.contracts.models import Action, EngineResult, ErrorInfo, ResponseContent, StartRequest

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test", "tests require a dedicated wp01_test database"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(
            name="test",
            version="1",
            model="test",
            max_clarification_turns=3,
            max_correction_attempts=2,
            sql_timeout_seconds=1,
            processing_timeout_seconds=10,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )
        entered = asyncio.Event()

        class Fixture:
            async def start(self, context):
                if context.original_question == "hold":
                    entered.set()
                    await asyncio.Event().wait()
                if context.original_question == "failure":
                    return EngineResult(
                        run_id=context.run_id,
                        status=RunStatus.FAILED,
                        outcome_reason="unresolved",
                        error=ErrorInfo(code="unresolved", message="no solution", stage="engine"),
                    )
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.WAITING,
                    action=Action.CLARIFY,
                    response=ResponseContent(message="Which?"),
                )

            async def resume(self, context):
                if context.interactions[-1].reply == "fail":
                    return EngineResult(
                        run_id=context.run_id,
                        status=RunStatus.FAILED,
                        outcome_reason="unresolved",
                        error=ErrorInfo(code="unresolved", message="no solution", stage="engine"),
                    )
                return await fixture_answer(store, context, "done")

        fixture = Fixture()
        manager = RunManager(store, {"fixture": fixture}, {"test": profile}, concurrency=1)
        await manager.open()

        def request(question):
            return StartRequest(
                engine="fixture", target="financial", question=question, profile="test"
            )

        waiting = await manager.start("owner", request("waiting"))

        async def wait_for(run_id, status):
            async with asyncio.timeout(5):
                while True:
                    view = await manager.poll("owner", run_id)
                    if view.status == status:
                        return view
                    await asyncio.sleep(0.01)

        await wait_for(waiting.run_id, RunStatus.WAITING)
        holding = await manager.start("owner", request("hold"))
        await entered.wait()
        queued = await manager.start("owner", request("failure"))
        await manager.close()
        await manager.open()
        interrupted = await wait_for(holding.run_id, RunStatus.FAILED)
        assert interrupted.outcome_reason == "interrupted" and interrupted.terminal_action is None
        failed = await wait_for(queued.run_id, RunStatus.FAILED)
        assert failed.outcome_reason == "unresolved" and failed.initial_action is None
        assert (await manager.poll("owner", waiting.run_id)).status == RunStatus.WAITING
        await manager.resume("owner", waiting.run_id, "reply")
        complete = await wait_for(waiting.run_id, RunStatus.COMPLETED)
        assert (
            complete.initial_action == Action.CLARIFY and complete.terminal_action == Action.ANSWER
        )
        failing = await manager.start("owner", request("clarify then fail"))
        await wait_for(failing.run_id, RunStatus.WAITING)
        await manager.resume("owner", failing.run_id, "fail")
        failure = await wait_for(failing.run_id, RunStatus.FAILED)
        assert failure.initial_action == Action.CLARIFY and failure.terminal_action is None
        assert failure.outcome_reason == "unresolved"
        await manager.close()
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_capacity_timeout_delivery_and_linkage():
    from app.application.run_manager import QueueFull, RunManager
    from app.contracts.models import Action, EngineResult, ResponseContent, StartRequest

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(
            name="test",
            version="1",
            model="test",
            max_clarification_turns=1,
            max_correction_attempts=2,
            sql_timeout_seconds=1,
            processing_timeout_seconds=0.3,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )
        entered = asyncio.Event()
        release = asyncio.Event()

        class Fixture:
            async def start(self, context):
                if context.original_question == "hold":
                    entered.set()
                    await release.wait()
                if context.original_question == "timeout":
                    await asyncio.Event().wait()
                if context.original_question == "late":
                    try:
                        await asyncio.Event().wait()
                    except asyncio.CancelledError:
                        await asyncio.sleep(.02)
                    return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                        action=Action.REFUSE, response=ResponseContent(message="late"))
                if context.original_question == "invalid":
                    missing_id = uuid4()
                    return EngineResult(
                        run_id=context.run_id,
                        status=RunStatus.COMPLETED,
                        action=Action.ANSWER,
                        response=ResponseContent(message="done", delivered_result_id=missing_id),
                        result_reference=missing_id,
                    )
                result_id = uuid4()
                query = QueryResult(
                    columns=(Column(name="v", database_type="int"),),
                    rows=((encode_value(9),),),
                    row_count=1,
                    is_complete=True,
                )
                await store.save_result(
                    ResultRecord(
                        result_id=result_id,
                        run_id=context.run_id,
                        candidate_id=uuid4(),
                        sql="SELECT 9",
                        outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=query),
                        is_final_candidate=True,
                        is_selected=True,
                        is_delivered=True,
                    )
                )
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.COMPLETED,
                    action=Action.ANSWER,
                    response=ResponseContent(message="done", delivered_result_id=result_id),
                    result_reference=result_id,
                )

            async def resume(self, context):
                raise AssertionError("unexpected resume")

        manager = RunManager(
            store, {"fixture": Fixture()}, {"test": profile}, concurrency=1, queue_capacity=1
        )
        await manager.open()

        def request(question):
            return StartRequest(
                engine="fixture", target="financial", question=question, profile="test"
            )

        async def wait_for(run_id, status):
            async with asyncio.timeout(5):
                while True:
                    view = await manager.poll("owner", run_id)
                    if view.status == status:
                        return view
                    await asyncio.sleep(0.01)

        first = await manager.start("owner", request("hold"))
        await entered.wait()
        second = await manager.start("owner", request("timeout"))
        with pytest.raises(QueueFull):
            await manager.start("owner", request("overflow"))
        release.set()
        await wait_for(first.run_id, RunStatus.COMPLETED)
        delivered = await manager.result("owner", first.run_id)
        assert await store.get_result_reference("owner", first.run_id) == delivered.result_id
        with pytest.raises(LookupError):
            await store.get_result_reference("other", first.run_id)
        assert decode_value(delivered.result.rows[0][0]) == 9
        with pytest.raises(LookupError):
            await manager.result("other", first.run_id)
        with pytest.raises(LookupError):
            await manager.evidence("other", first.run_id)
        failed = await wait_for(second.run_id, RunStatus.FAILED)
        assert failed.error.code == "TimeoutError" and failed.terminal_action is None
        late = await manager.start("owner", request("late"))
        late_failed = await wait_for(late.run_id, RunStatus.FAILED)
        assert late_failed.error.code == "TimeoutError" and late_failed.terminal_action is None
        invalid = await manager.start("owner", request("invalid"))
        failed_reference = await wait_for(invalid.run_id, RunStatus.FAILED)
        assert failed_reference.outcome_reason == "invalid_result_reference"
        assert failed_reference.terminal_action is None
        span_id = uuid4()
        with pytest.raises(ValueError, match="terminal"):
            await store.save_span(TraceSpan(
                span_id=span_id,
                run_id=first.run_id,
                operation="test",
                component="test",
                status="ok",
                started_at=datetime.now(UTC),
            ))
        assert not (await manager.evidence("owner", first.run_id)).spans
        with pytest.raises(ValueError, match="terminal"):
            await store.save_usage(
                Usage(
                    invocation_id=uuid4(),
                    run_id=second.run_id,
                    span_id=span_id,
                    model="x",
                    deployment="x",
                    status="ok",
                )
            )
        await manager.close()
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_worker_failure_stops_admission_and_recovers_queued_work():
    from app.application.run_manager import RunManager
    from app.contracts.models import StartRequest

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(
            name="test",
            version="1",
            model="test",
            max_clarification_turns=1,
            max_correction_attempts=2,
            sql_timeout_seconds=1,
            processing_timeout_seconds=5,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )

        class Fixture:
            async def start(self, context):
                return await fixture_answer(store, context, "done")

            async def resume(self, context):
                raise AssertionError("unexpected resume")

        request = StartRequest(
            engine="fixture", target="financial", question="test", profile="test"
        )
        manager = RunManager(store, {"fixture": Fixture()}, {"test": profile}, concurrency=1)
        await manager.open()

        async def fail(_run_id):
            raise OSError("database unavailable")

        manager._execute = fail
        pending = await manager.start("owner", request)
        async with asyncio.timeout(5):
            while manager._worker_error is None:
                await asyncio.sleep(0.01)
        with pytest.raises(RuntimeError, match="restart required"):
            await manager.start("owner", request)
        assert (await manager.poll("owner", pending.run_id)).status == RunStatus.QUEUED
        await manager.close()
        manager = RunManager(store, {"fixture": Fixture()}, {"test": profile}, concurrency=1)
        await manager.open()
        async with asyncio.timeout(5):
            while (await manager.poll("owner", pending.run_id)).status != RunStatus.COMPLETED:
                await asyncio.sleep(0.01)
        await manager.close()
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_clarification_budget_and_refusal():
    from app.application.run_manager import RunManager
    from app.contracts.models import Action, EngineResult, ResponseContent, StartRequest

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(
            name="evaluation",
            version="1",
            model="test",
            max_clarification_turns=1,
            max_correction_attempts=2,
            sql_timeout_seconds=1,
            processing_timeout_seconds=5,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )

        class Fixture:
            async def start(self, context):
                action = Action.REFUSE if context.original_question == "refuse" else Action.CLARIFY
                status = RunStatus.COMPLETED if action == Action.REFUSE else RunStatus.WAITING
                return EngineResult(
                    run_id=context.run_id,
                    status=status,
                    action=action,
                    response=ResponseContent(message="fixture"),
                )

            async def resume(self, context):
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.WAITING,
                    action=Action.CLARIFY,
                    response=ResponseContent(message="again"),
                )

        manager = RunManager(store, {"fixture": Fixture()}, {"evaluation": profile})
        await manager.open()

        def request(question):
            return StartRequest(
                engine="fixture", target="financial", question=question, profile="evaluation"
            )

        async def wait_for(run_id, status):
            async with asyncio.timeout(5):
                while True:
                    view = await manager.poll("owner", run_id)
                    if view.status == status:
                        return view
                    await asyncio.sleep(0.01)

        refused = await manager.start("owner", request("refuse"))
        refusal = await wait_for(refused.run_id, RunStatus.COMPLETED)
        assert refusal.initial_action == refusal.terminal_action == Action.REFUSE
        clarify = await manager.start("owner", request("clarify"))
        await wait_for(clarify.run_id, RunStatus.WAITING)
        await manager.resume("owner", clarify.run_id, "reply")
        failed = await wait_for(clarify.run_id, RunStatus.FAILED)
        assert failed.initial_action == Action.CLARIFY and failed.terminal_action is None
        assert failed.error.code == "ValueError"
        await manager.close()
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_cancelled_requests_finish_admission_after_commit():
    from contextlib import asynccontextmanager
    from sqlalchemy import select
    from app.application.run_manager import RunManager
    from app.contracts.models import Action, EngineResult, ResponseContent, StartRequest
    from app.persistence.schema import Run

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(
            name="test",
            version="1",
            model="test",
            max_clarification_turns=1,
            max_correction_attempts=2,
            sql_timeout_seconds=1,
            processing_timeout_seconds=5,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )

        class Fixture:
            starts = 0
            resumes = 0

            async def start(self, context):
                self.starts += 1
                return EngineResult(
                    run_id=context.run_id,
                    status=RunStatus.WAITING,
                    action=Action.CLARIFY,
                    response=ResponseContent(message="Which?"),
                )

            async def resume(self, context):
                self.resumes += 1
                assert context.interactions[0].reply == "reply"
                return await fixture_answer(store, context, "done")

        fixture = Fixture()
        manager = RunManager(store, {"fixture": fixture}, {"test": profile}, concurrency=1)
        await manager.open()
        original_begin = store.sessions.begin

        async def cancel_after_commit(operation):
            committed, release = asyncio.Event(), asyncio.Event()

            @asynccontextmanager
            async def delayed_begin():
                store.sessions.begin = original_begin
                async with original_begin() as session:
                    yield session
                committed.set()
                await release.wait()

            store.sessions.begin = delayed_begin
            caller = asyncio.create_task(operation())
            async with asyncio.timeout(5):
                await committed.wait()
            caller.cancel()
            with pytest.raises(asyncio.CancelledError):
                await caller
            release.set()

        request = StartRequest(
            engine="fixture", target="financial", question="test", profile="test"
        )
        await cancel_after_commit(lambda: manager.start("owner", request))
        async with store.sessions() as session:
            run_id = await session.scalar(select(Run.run_id).where(Run.owner_id == "owner"))

        async def wait_for(status):
            async with asyncio.timeout(5):
                while (await manager.poll("owner", run_id)).status != status:
                    await asyncio.sleep(0.01)

        await wait_for(RunStatus.WAITING)
        await cancel_after_commit(lambda: manager.resume("owner", run_id, "reply"))
        await wait_for(RunStatus.COMPLETED)
        assert fixture.starts == fixture.resumes == 1
        assert [message.content for message in await store.get_messages("owner", run_id)].count(
            "reply"
        ) == 1
        await manager.close()
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(
    not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required"
)
def test_lost_lease_stops_workers_and_rejects_admission():
    from sqlalchemy import text
    from app.application.run_manager import RunManager
    from app.contracts.models import StartRequest

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(
            name="test",
            version="1",
            model="test",
            max_clarification_turns=1,
            max_correction_attempts=2,
            sql_timeout_seconds=1,
            processing_timeout_seconds=5,
            knowledge_version="1",
            data_version="1",
            prompt_version="1",
        )
        entered, cancelled = asyncio.Event(), asyncio.Event()

        class Fixture:
            async def start(self, context):
                entered.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()

            async def resume(self, context):
                raise AssertionError("unexpected resume")

        request = StartRequest(
            engine="fixture", target="financial", question="test", profile="test"
        )
        manager = RunManager(store, {"fixture": Fixture()}, {"test": profile}, concurrency=1)
        await manager.open()
        pending = await manager.start("owner", request)
        await entered.wait()
        pid = await manager._lease.scalar(text("SELECT pg_backend_pid()"))
        async with engine.begin() as connection:
            assert await connection.scalar(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
        async with asyncio.timeout(5):
            await cancelled.wait()
        with pytest.raises(RuntimeError, match="restart required"):
            await manager.start("owner", request)
        await manager.close()
        replacement = RunManager(store, {"fixture": Fixture()}, {"test": profile}, concurrency=1)
        await replacement.open()
        interrupted = await replacement.poll("owner", pending.run_id)
        assert (
            interrupted.status == RunStatus.FAILED and interrupted.outcome_reason == "interrupted"
        )
        await replacement.close()
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required")
def test_timeout_records_cancelled_model_attempt_before_terminal():
    from types import SimpleNamespace
    from app.application.run_manager import RunManager
    from app.contracts.models import ModelRequest, StartRequest
    from app.integrations.llm import AzureModels
    from app.observability.recorder import EvidenceRecorder

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        profile = ExecutionProfile(name="fixture", version="2", model="fixture",
            max_clarification_turns=1, max_correction_attempts=0, sql_timeout_seconds=1,
            processing_timeout_seconds=.8, knowledge_version="fixture", data_version="fixture",
            prompt_version="fixture")

        class Fixture:
            async def start(self, context):
                async def create(**body):
                    try:
                        await asyncio.Event().wait()
                    except asyncio.CancelledError:
                        await asyncio.Event().wait()
                client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
                model = AzureModels(client, EvidenceRecorder(store, context.run_id))
                await model.invoke(ModelRequest(run_id=context.run_id, prompt_id="fixture",
                                                prompt_version="fixture", content="fixture"))

        manager = RunManager(store, {"fixture": Fixture()}, {"fixture": profile}, concurrency=1)
        await manager.open()
        try:
            view = await manager.start("owner", StartRequest(engine="fixture", target="financial",
                                                              question="fixture", profile="fixture"))
            async with asyncio.timeout(5):
                while (await manager.poll("owner", view.run_id)).status != RunStatus.FAILED:
                    await asyncio.sleep(.01)
            evidence = await manager.evidence("owner", view.run_id)
            assert len(evidence.usage) == 1 and evidence.usage[0].status == "unknown"
            assert evidence.usage[0].input_tokens is None and evidence.usage[0].estimated_cost is None
            assert evidence.usage_summary.chat_attempts == 1
            assert all(span.status != "running" and span.ended_at for span in evidence.spans)
            assert evidence.durations.complete
            with pytest.raises(ValueError, match="terminal"):
                await store.save_usage(evidence.usage[0])
        finally:
            await manager.close()
            await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")


@pytest.mark.skipif(not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required")
def test_runtime_bounds_evidence_lock_contention():
    from sqlalchemy import select, text
    from sqlalchemy.exc import DBAPIError
    from app.contracts.models import RunContext, RunRecord
    from app.main import APP_DATABASE_CONNECT_ARGS, APP_DATABASE_POOL_TIMEOUT
    from app.persistence.schema import Run

    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        db = create_async_engine(url, pool_timeout=APP_DATABASE_POOL_TIMEOUT,
                                 connect_args=APP_DATABASE_CONNECT_ARGS)
        store = Store(db)
        profile = ExecutionProfile(name="fixture", version="2", model="fixture",
            max_clarification_turns=1, max_correction_attempts=0, sql_timeout_seconds=1,
            processing_timeout_seconds=1, knowledge_version="fixture", data_version="fixture",
            prompt_version="fixture")
        run_id = uuid4()
        context = RunContext(run_id=run_id, owner_id="fixture", engine="fixture", target="financial",
                             original_question="fixture", profile=profile)
        await store.save_run(RunRecord(context=context, status=RunStatus.PROCESSING,
                                       created_at=datetime.now(UTC)))
        async with store.sessions.begin() as session:
            assert await session.scalar(text("SHOW lock_timeout")) == "3s"
            assert await session.scalar(text("SHOW statement_timeout")) == "10s"
            await session.scalar(select(Run).where(Run.run_id == run_id).with_for_update())
            record = TraceSpan(span_id=uuid4(), run_id=run_id, operation="fixture", component="fixture",
                               status="running", started_at=datetime.now(UTC))
            with pytest.raises(DBAPIError):
                async with asyncio.timeout(5):
                    await store.save_span(record)
        await db.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")
