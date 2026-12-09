"""Persistence adapter for the shared contracts."""

import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.contracts.models import MessageRecord, ResultRecord, RunRecord, TraceSpan, Usage
from app.persistence.schema import Message, Result, Run, Span, UsageRow


class Store:
    def __init__(self, engine: AsyncEngine):
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def save_run(self, record: RunRecord) -> None:
        async with self.sessions.begin() as session:
            existing = await session.scalar(
                select(Run).where(Run.run_id == record.context.run_id).with_for_update()
            )
            if existing is not None:
                original = existing.context
                current = record.context.model_dump(mode="json")
                immutable = (
                    "run_id",
                    "owner_id",
                    "engine",
                    "target",
                    "original_question",
                    "profile",
                )
                if any(original[key] != current[key] for key in immutable):
                    raise ValueError("run request and profile cannot change")
                if existing.initial_action and existing.initial_action != record.initial_action:
                    raise ValueError("initial action cannot change")
            values = dict(
                run_id=record.context.run_id,
                owner_id=record.context.owner_id,
                status=record.status.value,
                context=record.context.model_dump(mode="json"),
                initial_action=record.initial_action,
                terminal_action=record.terminal_action,
                outcome_reason=record.outcome_reason,
                created_at=record.created_at,
                completed_at=record.completed_at,
            )
            if existing is None:
                session.add(Run(**values))
            else:
                for key, value in values.items():
                    setattr(existing, key, value)

    async def save_message(self, record: MessageRecord) -> None:
        async with self.sessions.begin() as session:
            session.add(
                Message(
                    message_id=record.message_id,
                    run_id=record.run_id,
                    data=record.model_dump(mode="json"),
                )
            )

    async def save_span(self, record: TraceSpan) -> None:
        async with self.sessions.begin() as session:
            await self._require_nonterminal(session, record.run_id)
            row = await session.get(Span, record.span_id)
            if row is None:
                session.add(
                    Span(
                        span_id=record.span_id,
                        run_id=record.run_id,
                        parent_span_id=record.parent_span_id,
                        data=record.model_dump(mode="json"),
                    )
                )
            else:
                if row.run_id != record.run_id or row.parent_span_id != record.parent_span_id:
                    raise ValueError("span linkage cannot change")
                row.data = record.model_dump(mode="json")

    async def save_result(self, record: ResultRecord, *, span_id: UUID | None = None) -> None:
        async with self.sessions.begin() as session:
            await self._require_nonterminal(session, record.run_id)
            row = await session.scalar(
                select(Result).where(Result.result_id == record.result_id).with_for_update()
            )
            if row is None:
                session.add(
                    Result(
                        result_id=record.result_id,
                        run_id=record.run_id,
                        span_id=span_id,
                        data=record.model_dump(mode="json"),
                    )
                )
            else:
                if (
                    row.run_id != record.run_id
                    or row.data["candidate_id"] != str(record.candidate_id)
                    or (span_id is not None and span_id != row.span_id)
                ):
                    raise ValueError("result linkage cannot change")
                row.data = record.model_dump(mode="json")

    async def save_usage(self, record: Usage) -> None:
        async with self.sessions.begin() as session:
            await self._require_nonterminal(session, record.run_id)
            data = record.model_dump(mode="json")
            inserted = await session.scalar(
                insert(UsageRow)
                .values(invocation_id=record.invocation_id, run_id=record.run_id,
                        span_id=record.span_id, data=data)
                .on_conflict_do_nothing(index_elements=[UsageRow.invocation_id])
                .returning(UsageRow.invocation_id)
            )
            if inserted is None:
                existing = await session.get(UsageRow, record.invocation_id)
                if existing is None or Usage.model_validate(existing.data) != record:
                    raise ValueError("invocation identity cannot be reused for different usage")

    @staticmethod
    async def _require_nonterminal(session, run_id):
        run = await session.scalar(select(Run).where(Run.run_id == run_id).with_for_update())
        if run is None or run.status in ("COMPLETED", "FAILED"):
            raise ValueError("run is missing or terminal")

    async def save_engine_state(self, run_id: UUID, state: dict) -> None:
        """Persist a JSON state snapshot for a currently executing engine."""
        encoded = json.dumps(state, allow_nan=False)
        if not isinstance(state, dict):
            raise ValueError("engine state must be an object")
        async with self.sessions.begin() as session:
            row = await session.scalar(select(Run).where(Run.run_id == run_id).with_for_update())
            if row is None or row.status != "PROCESSING":
                raise ValueError("run is not processing")
            context = dict(row.context)
            context["engine_state_json"] = encoded
            row.context = context

    async def get_run(self, owner_id: str, run_id: UUID) -> RunRecord | None:
        async with self.sessions() as session:
            row = await session.scalar(
                select(Run).where(Run.run_id == run_id, Run.owner_id == owner_id)
            )
            if row is None:
                return None
            return RunRecord(
                context=row.context,
                status=row.status,
                initial_action=row.initial_action,
                terminal_action=row.terminal_action,
                outcome_reason=row.outcome_reason,
                created_at=row.created_at,
                completed_at=row.completed_at,
            )

    async def get_messages(self, owner_id: str, run_id: UUID) -> list[MessageRecord]:
        async with self.sessions() as session:
            found = await session.scalar(
                select(Run.run_id).where(Run.run_id == run_id, Run.owner_id == owner_id)
            )
            if found is None:
                raise LookupError("run not found")
            rows = (await session.scalars(select(Message).where(Message.run_id == run_id))).all()
            messages = [MessageRecord.model_validate(row.data) for row in rows]
            return sorted(messages, key=lambda message: (message.created_at, message.message_id))

    async def get_result_reference(self, owner_id: str, run_id: UUID) -> UUID | None:
        async with self.sessions() as session:
            row = await session.scalar(
                select(Run).where(Run.run_id == run_id, Run.owner_id == owner_id)
            )
            if row is None:
                raise LookupError("run not found")
            return row.result_reference

    async def get_evidence(
        self, owner_id: str, run_id: UUID
    ) -> tuple[list[TraceSpan], list[Usage]]:
        async with self.sessions() as session:
            found = await session.scalar(
                select(Run.run_id).where(Run.run_id == run_id, Run.owner_id == owner_id)
            )
            if found is None:
                raise LookupError("run not found")
            spans = (await session.scalars(select(Span).where(Span.run_id == run_id))).all()
            usage = (await session.scalars(select(UsageRow).where(UsageRow.run_id == run_id))).all()
            return (
                [TraceSpan.model_validate(row.data) for row in spans],
                [Usage.model_validate(row.data) for row in usage],
            )

    async def get_result(self, owner_id: str, run_id: UUID, result_id: UUID) -> ResultRecord | None:
        async with self.sessions() as session:
            row = await session.scalar(
                select(Result)
                .join(Run, Run.run_id == Result.run_id)
                .where(
                    Run.owner_id == owner_id, Run.run_id == run_id, Result.result_id == result_id
                )
            )
            return ResultRecord.model_validate(row.data) if row else None

    async def get_selected_result(self, owner_id: str, run_id: UUID) -> ResultRecord | None:
        async with self.sessions() as session:
            rows = (await session.scalars(
                select(Result).join(Run, Run.run_id == Result.run_id).where(
                    Run.owner_id == owner_id, Run.run_id == run_id,
                    Result.data["is_selected"].as_boolean().is_(True))
            )).all()
            if len(rows) > 1:
                raise RuntimeError("multiple selected results")
            return ResultRecord.model_validate(rows[0].data) if rows else None

    async def get_candidate_results(self, owner_id: str, run_id: UUID) -> list[ResultRecord]:
        async with self.sessions() as session:
            rows = (await session.scalars(
                select(Result).join(Run, Run.run_id == Result.run_id).where(
                    Run.owner_id == owner_id, Run.run_id == run_id)
            )).all()
            return [ResultRecord.model_validate(row.data) for row in rows]
