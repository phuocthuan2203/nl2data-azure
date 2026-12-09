"""Atomic product admission using the existing durable run representation."""

import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from app.application.measurement import transition
from app.application.run_manager import QueueFull, RunManager
from app.contracts.models import MessageRecord, RunContext, RunStatus, StartRequest
from app.persistence.schema import Message, Run
from app.product.auth import require_active
from app.product.contracts import AccountStatus, Principal
from app.product.schema import Admission, Settings, User


class IdempotencyConflict(Exception):
    pass


class InsufficientCredits(Exception):
    pass


class AdmissionClosed(Exception):
    pass


class ProductAdmission:
    def __init__(self, manager: RunManager):
        self.manager = manager

    async def admit(self, principal: Principal, request: StartRequest, key: str):
        require_active(principal)
        if not key or len(key) > 128 or not key.strip():
            raise ValueError("invalid idempotency key")
        if not all((request.engine.strip(), request.target.strip(), request.question.strip(),
                    request.profile.strip())):
            raise ValueError("request fields must not be blank")
        if request.engine not in self.manager.engines or request.profile not in self.manager.profiles:
            raise ValueError("unknown engine or profile")
        digest = hashlib.sha256(json.dumps(request.model_dump(mode="json"), sort_keys=True,
                                           separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        # RunManager shields operations from caller cancellation and waits on close.
        return await self.manager._admit(self._admit(principal, request, key, digest))

    async def _admit(self, principal, request, key, digest):
        manager = self.manager
        async with manager.admission:
            manager._ready()
            async with manager.store.sessions.begin() as session:
                settings = await session.scalar(select(Settings).where(Settings.id == 1).with_for_update())
                user = await session.scalar(select(User).where(User.id == principal.user_id).with_for_update())
                if user is None or user.status != AccountStatus.ACTIVE:
                    from fastapi import HTTPException
                    raise HTTPException(403, "Account unavailable")
                previous = await session.get(Admission, (principal.user_id, key))
                if previous:
                    if previous.request_hash != digest:
                        raise IdempotencyConflict()
                    row = await session.scalar(select(Run).where(Run.run_id == previous.run_id,
                                                                  Run.owner_id == principal.owner_id))
                    if row is None:
                        raise RuntimeError("admission linkage is inconsistent")
                    return manager._view(row)
                if settings is None or not settings.admission_enabled:
                    raise AdmissionClosed()
                if user.credits < 1:
                    raise InsufficientCredits()
                if manager.queue.full():
                    raise QueueFull("run queue is full")
                now = datetime.now(UTC)
                context = RunContext(run_id=uuid4(), owner_id=principal.owner_id,
                                     engine=request.engine, target=request.target,
                                     original_question=request.question,
                                     profile=manager.profiles[request.profile])
                row = Run(run_id=context.run_id, owner_id=context.owner_id, status=RunStatus.QUEUED,
                          context=context.model_dump(mode="json"), created_at=now)
                session.add(row)
                await session.flush()
                transition(session, context.run_id, RunStatus.QUEUED, now)
                message = MessageRecord(message_id=uuid4(), run_id=context.run_id, role="user",
                                        content=request.question, created_at=now)
                session.add(Message(message_id=message.message_id, run_id=context.run_id,
                                    data=message.model_dump(mode="json")))
                session.add(Admission(user_id=user.id, key=key, request_hash=digest,
                                      run_id=context.run_id))
                user.credits -= 1
                view = manager._view(row)
            manager.queue.put_nowait(context.run_id)
            return view
