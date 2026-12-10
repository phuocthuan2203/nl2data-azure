"""Atomic product admission using the existing durable run representation."""

import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import func, select

from app.application.measurement import transition
from app.application.run_manager import QueueFull, RunManager
from app.contracts.models import MessageRecord, RunContext, RunStatus, StartRequest
from app.persistence.schema import Message, Run
from app.product.admin.schema import AdminSettings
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
    def __init__(self, manager: RunManager, targets=("financial",)):
        self.manager = manager
        self.targets = frozenset(targets)

    async def resume(self, principal, run_id, reply):
        require_active(principal)

        async def authorize(session):
            user = await session.scalar(select(User).where(User.id == principal.user_id).with_for_update())
            if user is None or user.status != AccountStatus.ACTIVE:
                from fastapi import HTTPException
                raise HTTPException(403, "Approval required" if user and user.status == AccountStatus.PENDING else "Account unavailable")

        return await self.manager.resume(principal.owner_id, run_id, reply, authorize=authorize)

    async def admit(self, principal: Principal, request: StartRequest, key: str):
        require_active(principal)
        if not key or len(key) > 128 or not key.strip():
            raise ValueError("invalid idempotency key")
        if not all((request.engine.strip(), request.target.strip(), request.question.strip(),
                    request.profile.strip())):
            raise ValueError("request fields must not be blank")
        if (request.engine not in self.manager.engines or request.profile not in self.manager.profiles
                or request.target not in self.targets):
            raise ValueError("unknown engine or profile")
        digest = hashlib.sha256(json.dumps(request.model_dump(mode="json"), sort_keys=True,
                                           separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
        return await self.manager.admit_persisted(
            lambda has_capacity: self._persist(principal, request, key, digest, has_capacity)
        )

    async def _persist(self, principal, request, key, digest, has_capacity):
        manager = self.manager
        async with manager.store.sessions.begin() as session:
            settings = await session.scalar(select(Settings).where(Settings.id == 1).with_for_update())
            user = await session.scalar(select(User).where(User.id == principal.user_id).with_for_update())
            if user is None or user.status not in (AccountStatus.ACTIVE, AccountStatus.PENDING):
                from fastapi import HTTPException
                raise HTTPException(403, "Account unavailable")
            if user.status != AccountStatus.ACTIVE:
                from fastapi import HTTPException
                raise HTTPException(403, "Approval required")
            previous = await session.get(Admission, (principal.user_id, key))
            if previous:
                if previous.deleted_at is not None:
                    raise IdempotencyConflict()
                if previous.request_hash != digest:
                    raise IdempotencyConflict()
                row = await session.scalar(select(Run).where(Run.run_id == previous.run_id,
                                                              Run.owner_id == principal.owner_id))
                if row is None:
                    raise RuntimeError("admission linkage is inconsistent")
                return manager.run_view(row), False
            if settings is None or not settings.admission_enabled:
                raise AdmissionClosed()
            config = await session.get(AdminSettings, 1)
            if config is None or request.engine not in config.enabled_engines:
                raise AdmissionClosed()
            consumed = await session.scalar(select(func.count()).select_from(Admission))
            if consumed >= config.admission_limit:
                raise AdmissionClosed()
            if user.credits < 1:
                raise InsufficientCredits()
            if not has_capacity:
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
            view = manager.run_view(row)
        return view, True
