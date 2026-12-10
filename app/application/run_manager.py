"""Detached, bounded execution of durable runs in a single application process."""

import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.application.measurement import summarize_durations, summarize_usage, transition
from app.application.deadline import run_deadline
from app.application.public_evidence import public_span, public_usage
from app.contracts.models import (
    Action,
    CandidateEvidence,
    EngineResult,
    ErrorInfo,
    EvidenceView,
    ExecutionProfile,
    ExecutionStatus,
    Interaction,
    MessageRecord,
    ResultRecord,
    ResultView,
    RunContext,
    RunStatus,
    RunView,
    StartRequest,
)
from app.contracts.ports import Engine
from app.persistence.schema import Message, Result, Run
from app.persistence.store import Store


logger = logging.getLogger(__name__)


class QueueFull(Exception):
    """The manager cannot admit another queued run."""


class InvalidTransition(Exception):
    """The requested run transition is not valid."""


class RunManager:
    def __init__(
        self,
        store: Store,
        engines: dict[str, Engine],
        profiles: dict[str, ExecutionProfile],
        *,
        concurrency: int = 5,
        queue_capacity: int = 100,
    ):
        if concurrency < 1 or queue_capacity < 1:
            raise ValueError("concurrency and queue_capacity must be positive")
        self.store, self.engines, self.profiles = store, engines, profiles
        self.queue: asyncio.Queue[UUID] = asyncio.Queue(maxsize=queue_capacity)
        self.concurrency = concurrency
        self.product_concurrency_settings = False
        self.workers: list[asyncio.Task] = []
        self.admission = asyncio.Lock()
        self._lease = None
        self._worker_error: BaseException | None = None
        self._admissions: set[asyncio.Task] = set()
        self._closing = False
        self._lease_monitor: asyncio.Task | None = None

    async def open(self) -> None:
        """Recover durable state before accepting requests; invoke once per process."""
        if self.workers:
            raise RuntimeError("manager is already open")
        self._lease = await self.store.sessions.kw["bind"].connect()
        acquired = False
        try:
            acquired = await self._lease.scalar(text("SELECT pg_try_advisory_lock(574506839124)"))
            if not acquired:
                raise RuntimeError("another run manager owns this database")
            await self._lease.commit()
            await self._recover()
        except BaseException:
            if acquired:
                await self._lease.execute(text("SELECT pg_advisory_unlock(574506839124)"))
            await self._lease.close()
            self._lease = None
            raise
        self._worker_error = None
        self._closing = False
        self._lease_monitor = asyncio.create_task(self._monitor_lease())
        self.workers = [asyncio.create_task(self._worker()) for _ in range(self.concurrency)]
        for worker in self.workers:
            worker.add_done_callback(self._worker_finished)

    async def _recover(self) -> None:
        async with self.store.sessions.begin() as session:
            rows = (
                await session.scalars(
                    select(Run)
                    .where(Run.status.in_([RunStatus.QUEUED, RunStatus.PROCESSING]))
                    .with_for_update()
                )
            ).all()
            queued = []
            for row in rows:
                if row.status == RunStatus.PROCESSING:
                    row.status = RunStatus.FAILED
                    row.outcome_reason = "interrupted"
                    row.error = ErrorInfo(
                        code="interrupted",
                        message="Execution interrupted by restart",
                        stage="run_manager",
                    ).model_dump(mode="json")
                    row.completed_at = datetime.now(UTC)
                    transition(session, row.run_id, RunStatus.FAILED, row.completed_at, interrupted=True)
                else:
                    queued.append(row.run_id)
            if len(queued) > self.queue.maxsize:
                raise QueueFull("durable queue exceeds configured capacity")
        for run_id in queued:
            self.queue.put_nowait(run_id)

    def _fail(self, error: BaseException) -> None:
        if self._worker_error is not None:
            return
        self._worker_error = error
        logger.error("Run manager stopped (%s); durable recovery is required", type(error).__name__)
        for worker in self.workers:
            worker.cancel()

    def _worker_finished(self, worker: asyncio.Task) -> None:
        if not worker.cancelled() and worker.exception() is not None:
            self._fail(worker.exception())

    async def _monitor_lease(self) -> None:
        try:
            while True:
                await asyncio.sleep(0.2)
                await self._lease.execute(text("SELECT 1"))
                await self._lease.commit()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._fail(exc)

    async def close(self) -> None:
        self._closing = True
        if self._admissions:
            await asyncio.gather(*tuple(self._admissions), return_exceptions=True)
        if self._lease_monitor is not None:
            self._lease_monitor.cancel()
            await asyncio.gather(self._lease_monitor, return_exceptions=True)
            self._lease_monitor = None
        for worker in self.workers:
            worker.cancel()
        await asyncio.gather(*self.workers, return_exceptions=True)
        self.workers.clear()
        while not self.queue.empty():
            self.queue.get_nowait()
            self.queue.task_done()
        if self._lease is not None:
            try:
                await self._lease.execute(text("SELECT pg_advisory_unlock(574506839124)"))
            except SQLAlchemyError:
                logger.warning("Run manager lease connection was lost")
            finally:
                await self._lease.close()
                self._lease = None

    def _ready(self) -> None:
        if self._worker_error is not None:
            raise RuntimeError("run manager failed; restart required") from self._worker_error
        if self._closing or not self.workers or any(worker.done() for worker in self.workers):
            raise RuntimeError("manager is not open")

    async def _admit(self, operation):
        task = asyncio.create_task(operation)
        self._admissions.add(task)

        def finished(done):
            self._admissions.discard(done)
            if not done.cancelled():
                done.exception()  # Observe errors even if the caller disconnected.

        task.add_done_callback(finished)
        return await asyncio.shield(task)

    def is_ready(self) -> bool:
        """Report whether the manager can safely accept work."""
        try:
            self._ready()
        except RuntimeError:
            return False
        return True

    async def admit_persisted(self, operation):
        """Serialize a durable admission and enqueue its newly committed run.

        The callback receives queue capacity and returns (view, is_new) only
        after committing its transaction. Existing idempotent runs may be returned
        even when the queue is full. A committed run is recovered on restart.
        """
        async def admit():
            async with self.admission:
                self._ready()
                view, is_new = await operation(not self.queue.full())
                if is_new:
                    try:
                        self.queue.put_nowait(view.run_id)
                    except Exception as exc:
                        self._fail(exc)
                        raise RuntimeError("committed admission requires recovery") from exc
                return view

        return await self._admit(admit())

    @staticmethod
    def run_view(row: Run) -> RunView:
        """Convert a persisted run to the public view."""
        return RunManager._view(row)

    async def start(self, owner_id: str, request: StartRequest) -> RunView:
        self._ready()
        if request.engine not in self.engines or request.profile not in self.profiles:
            raise ValueError("unknown engine or profile")
        context = RunContext(
            run_id=uuid4(),
            owner_id=owner_id,
            engine=request.engine,
            target=request.target,
            original_question=request.question,
            profile=self.profiles[request.profile],
        )
        return await self._admit(self._start(context, request))

    async def _start(self, context: RunContext, request: StartRequest) -> RunView:
        async with self.admission:
            self._ready()
            if self.queue.full():
                raise QueueFull("run queue is full")
            now = datetime.now(UTC)
            async with self.store.sessions.begin() as session:
                session.add(
                    Run(
                        run_id=context.run_id,
                        owner_id=context.owner_id,
                        status=RunStatus.QUEUED,
                        context=context.model_dump(mode="json"),
                        created_at=now,
                    )
                )
                await session.flush()
                transition(session, context.run_id, RunStatus.QUEUED, now)
                message = MessageRecord(
                    message_id=uuid4(),
                    run_id=context.run_id,
                    role="user",
                    content=request.question,
                    created_at=now,
                )
                session.add(
                    Message(
                        message_id=message.message_id,
                        run_id=context.run_id,
                        data=message.model_dump(mode="json"),
                    )
                )
            self.queue.put_nowait(context.run_id)
        return RunView(run_id=context.run_id, owner_id=context.owner_id, status=RunStatus.QUEUED)

    async def poll(self, owner_id: str, run_id: UUID) -> RunView:
        async with self.store.sessions() as session:
            row = await session.scalar(
                select(Run).where(Run.run_id == run_id, Run.owner_id == owner_id)
            )
            if row is None:
                raise LookupError("run not found")
            return self._view(row)

    async def evidence(self, owner_id: str, run_id: UUID) -> EvidenceView:
        spans, usage = await self.store.get_evidence(owner_id, run_id)
        record = await self.store.get_run(owner_id, run_id)
        if record is None:
            raise LookupError("run not found")
        view = await self.poll(owner_id, run_id)
        selected = await self.store.get_selected_result(owner_id, run_id)
        candidates = await self.store.get_candidate_results(owner_id, run_id)
        delivered = view.response.delivered_result_id if view.response else None
        if delivered and (selected is None or selected.result_id != delivered or not selected.is_delivered):
            raise RuntimeError("delivered result linkage is inconsistent")
        end = record.completed_at or datetime.now(UTC)
        elapsed = (end - record.created_at).total_seconds()
        return EvidenceView(
            run_id=run_id, owner_id=owner_id,
            spans=tuple(public_span(span) for span in spans if span.operation != "run.transition"),
            usage=tuple(public_usage(item) for item in usage),
            usage_summary=summarize_usage(spans, usage),
            durations=summarize_durations(record, spans, end),
            engine=record.context.engine, target=record.context.target, profile=record.context.profile,
            elapsed_seconds=max(0, elapsed),
            selected_candidate_id=selected.candidate_id if selected else None,
            selected_result_id=selected.result_id if selected else None,
            selected_sql=selected.sql if selected else None,
            delivered_result_id=delivered,
            candidates=tuple(CandidateEvidence(
                candidate_id=item.candidate_id, result_id=item.result_id, sql=item.sql,
                status=item.outcome.status,
                error=(ErrorInfo(code=item.outcome.error.code, stage=item.outcome.error.stage,
                                 message="Operation failed") if item.outcome.error else None),
                is_final_candidate=item.is_final_candidate, is_selected=item.is_selected,
                is_delivered=item.is_delivered) for item in candidates),
        )

    async def result(self, owner_id: str, run_id: UUID) -> ResultView:
        view = await self.poll(owner_id, run_id)
        if view.status != RunStatus.COMPLETED or view.terminal_action != Action.ANSWER:
            raise LookupError("delivered result not found")
        result_id = view.response.delivered_result_id if view.response else None
        if result_id is None:
            raise LookupError("delivered result not found")
        record = await self.store.get_result(owner_id, run_id, result_id)
        if record is None or not record.is_delivered or record.outcome.result is None:
            raise LookupError("delivered result not found")
        return ResultView(
            run_id=run_id, owner_id=owner_id, result_id=result_id, result=record.outcome.result
        )

    async def resume(self, owner_id: str, run_id: UUID, reply: str, *, authorize=None) -> RunView:
        self._ready()
        return await self._admit(self._resume(owner_id, run_id, reply, authorize=authorize))

    async def abandon(self, owner_id: str, run_id: UUID) -> RunView:
        self._ready()
        return await self._admit(self._abandon(owner_id, run_id))

    async def _abandon(self, owner_id: str, run_id: UUID) -> RunView:
        async with self.admission:
            self._ready()
            async with self.store.sessions.begin() as session:
                row = await session.scalar(
                    select(Run)
                    .where(Run.run_id == run_id, Run.owner_id == owner_id)
                    .with_for_update()
                )
                if row is None:
                    raise LookupError("run not found")
                if row.status == RunStatus.FAILED and row.outcome_reason == "abandoned":
                    return self._view(row)
                if row.status != RunStatus.WAITING:
                    raise InvalidTransition("run is not waiting")
                now = datetime.now(UTC)
                row.status = RunStatus.FAILED
                row.outcome_reason = "abandoned"
                row.error = ErrorInfo(
                    code="abandoned",
                    message="Run abandoned while waiting for clarification",
                    stage="run_manager",
                ).model_dump(mode="json")
                row.response = None
                row.completed_at = now
                transition(session, run_id, RunStatus.FAILED, now)
                return self._view(row)

    async def _resume(self, owner_id: str, run_id: UUID, reply: str, *, authorize=None) -> RunView:
        async with self.admission:
            self._ready()
            if self.queue.full():
                raise QueueFull("run queue is full")
            async with self.store.sessions.begin() as session:
                if authorize is not None:
                    await authorize(session)
                row = await session.scalar(
                    select(Run)
                    .where(Run.run_id == run_id, Run.owner_id == owner_id)
                    .with_for_update()
                )
                if row is None:
                    raise LookupError("run not found")
                if row.status != RunStatus.WAITING:
                    raise InvalidTransition("run is not waiting")
                context = RunContext.model_validate(row.context)
                interaction = Interaction(clarification=row.response["message"], reply=reply)
                context = context.model_copy(
                    update={"interactions": (*context.interactions, interaction)}
                )
                message = MessageRecord(
                    message_id=uuid4(),
                    run_id=run_id,
                    role="user",
                    content=reply,
                    created_at=datetime.now(UTC),
                )
                session.add(
                    Message(
                        message_id=message.message_id,
                        run_id=run_id,
                        data=message.model_dump(mode="json"),
                    )
                )
                row.context = context.model_dump(mode="json")
                row.status = RunStatus.QUEUED
                transition(session, run_id, RunStatus.QUEUED, message.created_at)
                row.response = None
                view = self._view(row)
            self.queue.put_nowait(run_id)
        return view

    @staticmethod
    def _view(row: Run) -> RunView:
        return RunView(
            run_id=row.run_id,
            owner_id=row.owner_id,
            status=row.status,
            initial_action=row.initial_action,
            terminal_action=row.terminal_action,
            outcome_reason=row.outcome_reason,
            response=row.response,
            error=row.error,
        )

    async def _worker(self) -> None:
        while True:
            run_id = await self.queue.get()
            try:
                await self._execute(run_id)
            finally:
                self.queue.task_done()

    async def _execute(self, run_id: UUID) -> None:
        while True:
            context = None
            async with self.store.sessions.begin() as session:
                if self.product_concurrency_settings:
                    from app.product.admin.schema import AdminSettings
                    from app.product.schema import Settings
                    await session.scalar(select(Settings).where(Settings.id == 1).with_for_update())
                    config = await session.get(AdminSettings, 1)
                    limit = config.concurrent_run_limit if config else 5
                    active = await session.scalar(select(func.count()).select_from(Run).where(Run.status == RunStatus.PROCESSING))
                    if active >= limit:
                        continue_waiting = True
                    else:
                        continue_waiting = False
                else:
                    continue_waiting = False
                if not continue_waiting:
                    row = await session.scalar(select(Run).where(Run.run_id == run_id).with_for_update())
                    if row is None or row.status != RunStatus.QUEUED:
                        return
                    row.status = RunStatus.PROCESSING
                    transition(session, run_id, RunStatus.PROCESSING, datetime.now(UTC))
                    context = RunContext.model_validate(row.context)
            if context is not None:
                break
            await asyncio.sleep(.1)
        try:
            engine = self.engines[context.engine]
            method = engine.resume if context.interactions else engine.start
            deadline = asyncio.get_running_loop().time() + context.profile.processing_timeout_seconds
            token = run_deadline.set(deadline)
            try:
                async with asyncio.timeout_at(deadline) as timeout:
                    result = await method(context)
                if timeout.expired() or asyncio.get_running_loop().time() >= deadline:
                    raise TimeoutError("run deadline exhausted")
            finally:
                run_deadline.reset(token)
            self._validate_result(context, result)
        except Exception as exc:
            result = EngineResult(
                run_id=run_id,
                status=RunStatus.FAILED,
                outcome_reason="execution_error",
                error=ErrorInfo(
                    code=type(exc).__name__,
                    message="Engine execution failed",
                    stage="run_manager",
                ),
            )
        async with self.store.sessions.begin() as session:
            row = await session.scalar(select(Run).where(Run.run_id == run_id).with_for_update())
            if row is None or row.status != RunStatus.PROCESSING:
                return
            delivered_id = result.response.delivered_result_id if result.response else None
            references = {value for value in (result.result_reference, delivered_id) if value}
            invalid_reference = (
                result.result_reference is not None
                and delivered_id is not None
                and result.result_reference != delivered_id
            )
            delivery_row = None
            delivery_record = None
            for reference in references:
                referenced = await session.scalar(
                    select(Result).where(Result.result_id == reference, Result.run_id == run_id).with_for_update()
                )
                if (
                    referenced is None
                    or not referenced.data["is_selected"]
                ):
                    invalid_reference = True
                elif reference == delivered_id:
                    record = ResultRecord.model_validate(referenced.data)
                    if (not record.is_final_candidate or record.outcome.status != ExecutionStatus.SUCCESS
                            or record.outcome.result is None or not record.outcome.result.is_complete):
                        invalid_reference = True
                    else:
                        delivery_row, delivery_record = referenced, record
            if invalid_reference:
                result = EngineResult(
                    run_id=run_id,
                    status=RunStatus.FAILED,
                    outcome_reason="invalid_result_reference",
                    error=ErrorInfo(
                        code="invalid_result_reference",
                        message="Selected result is unavailable",
                        stage="run_manager",
                    ),
                )
            elif delivery_row is not None:
                delivery_row.data = delivery_record.model_copy(update={"is_delivered": True}).model_dump(mode="json")
            row.status = result.status
            transition_time = datetime.now(UTC)
            transition(session, run_id, result.status, transition_time)
            row.result_reference = result.result_reference
            row.outcome_reason = result.outcome_reason
            row.response = result.response.model_dump(mode="json") if result.response else None
            row.error = result.error.model_dump(mode="json") if result.error else None
            if result.action is not None and row.initial_action is None:
                row.initial_action = result.action
            if result.status == RunStatus.COMPLETED:
                row.terminal_action = result.action
            if result.status in (RunStatus.COMPLETED, RunStatus.FAILED):
                row.completed_at = transition_time
            if result.response:
                msg = MessageRecord(
                    message_id=uuid4(),
                    run_id=run_id,
                    role="assistant",
                    content=result.response.message,
                    action=result.action,
                    created_at=datetime.now(UTC),
                )
                session.add(
                    Message(
                        message_id=msg.message_id, run_id=run_id, data=msg.model_dump(mode="json")
                    )
                )

    @staticmethod
    def _validate_result(context: RunContext, result: EngineResult) -> None:
        if result.run_id != context.run_id:
            raise ValueError("engine returned a different run ID")
        if result.status == RunStatus.WAITING:
            if result.action != Action.CLARIFY or result.response is None:
                raise ValueError("waiting requires a clarification")
            if len(context.interactions) >= context.profile.max_clarification_turns:
                raise ValueError("clarification limit exceeded")
        elif result.status == RunStatus.COMPLETED:
            if result.action not in (Action.ANSWER, Action.REFUSE) or result.response is None:
                raise ValueError("completed requires an answer or refusal")
            if result.action == Action.ANSWER and (result.result_reference is None or
                    result.response.delivered_result_id != result.result_reference):
                raise ValueError("answer requires the same delivered result reference")
        elif result.status == RunStatus.FAILED:
            if (not result.outcome_reason or result.error is None or result.action is not None
                    or result.response is not None or result.result_reference is not None):
                raise ValueError("failed requires a reason and error without an action")
        else:
            raise ValueError("engine returned a nonterminal execution status")
