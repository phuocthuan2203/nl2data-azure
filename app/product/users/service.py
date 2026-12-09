"""Transactional subject binding and one-time administrator bootstrap."""

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.product.admin.schema import AdminSettings
from app.product.auth import bootstrap_eligible, require_active
from app.product.contracts import AccountStatus, Principal, Role, VerifiedIdentity
from app.product.schema import AuditEvent, Settings, User


class UserService:
    def __init__(self, engine: AsyncEngine):
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def resolve(self, identity: VerifiedIdentity) -> Principal:
        async with self.sessions.begin() as session:
            await session.execute(insert(Settings).values(id=1, admission_enabled=False,
                                  bootstrap_user_id=None).on_conflict_do_nothing())
            settings = await session.scalar(select(Settings).where(Settings.id == 1).with_for_update())
            config = await session.get(AdminSettings, 1)
            initial_credits = config.initial_credits if config else 30
            await session.execute(insert(User).values(
                id=uuid4(), provider=identity.provider, subject=identity.subject,
                email=identity.email if identity.email_verified else None,
                role=Role.USER.value, status=AccountStatus.ACTIVE.value, credits=initial_credits,
                created_at=datetime.now(UTC),
            ).on_conflict_do_nothing(index_elements=[User.provider, User.subject]))
            user = await session.scalar(select(User).where(
                User.provider == identity.provider, User.subject == identity.subject).with_for_update())
            if identity.email_verified:
                user.email = identity.email
            if (settings.bootstrap_user_id is None and bootstrap_eligible(identity)
                    and user.status == AccountStatus.ACTIVE.value):
                user.role = Role.ADMIN.value
                settings.bootstrap_user_id = user.id
                session.add(AuditEvent(id=uuid4(), actor_id=user.id, subject_id=user.id,
                                       action="bootstrap_admin", details={},
                                       created_at=datetime.now(UTC)))
            principal = Principal(user.id, Role(user.role), AccountStatus(user.status))
        return require_active(principal)

    async def me(self, principal: Principal) -> dict:
        async with self.sessions() as session:
            user = await session.get(User, principal.user_id)
            if user is None:
                from fastapi import HTTPException
                raise HTTPException(status_code=401, detail="Account unavailable")
            current = require_active(Principal(user.id, Role(user.role), AccountStatus(user.status)))
            return {"id": str(user.id), "email": user.email, "role": current.role.value,
                    "status": current.status.value, "credits": user.credits,
                    "destination": "/admin" if current.role == Role.ADMIN else "/user"}
