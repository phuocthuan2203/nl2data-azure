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
    def __init__(self, engine: AsyncEngine, allowed_new_emails=None, auto_approved_email=None):
        self.allowed_new_emails = allowed_new_emails
        self.auto_approved_emails = frozenset(email.strip() for email in (auto_approved_email or '').split(',') if email.strip())
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def resolve(self, identity: VerifiedIdentity, display_name: str | None = None) -> Principal:
        if not identity.email_verified or not identity.email:
            from fastapi import HTTPException
            raise HTTPException(401, "Verified Google identity required")
        async with self.sessions.begin() as session:
            await session.execute(insert(Settings).values(id=1, admission_enabled=False,
                                  bootstrap_user_id=None).on_conflict_do_nothing())
            settings = await session.scalar(select(Settings).where(Settings.id == 1).with_for_update())
            config = await session.get(AdminSettings, 1)
            initial_credits = config.initial_credits if config else 30
            existing = await session.scalar(select(User.id).where(
                User.provider == identity.provider, User.subject == identity.subject))
            if existing is None and self.allowed_new_emails is not None:
                from fastapi import HTTPException
                if (not identity.email_verified or not identity.email
                        or identity.email.casefold() not in self.allowed_new_emails):
                    raise HTTPException(403, "Registration is restricted")
            display_name = display_name.strip()[:200] if display_name and display_name.strip() else None
            await session.execute(insert(User).values(
                id=uuid4(), provider=identity.provider, subject=identity.subject,
                email=identity.email if identity.email_verified else None,
                role=Role.USER.value,
                status=(AccountStatus.ACTIVE.value if identity.email in self.auto_approved_emails
                        else AccountStatus.PENDING.value), credits=initial_credits,
                initial_credit_grant=initial_credits,
                created_at=datetime.now(UTC),
            ).on_conflict_do_nothing(index_elements=[User.provider, User.subject]))
            user = await session.scalar(select(User).where(
                User.provider == identity.provider, User.subject == identity.subject).with_for_update())
            if (existing is not None and user.role == Role.USER.value
                    and user.status == AccountStatus.PENDING.value and identity.email in self.auto_approved_emails):
                revoked = await session.scalar(select(AuditEvent.id).where(
                    AuditEvent.subject_id == user.id, AuditEvent.action == 'admin.user.update',
                    AuditEvent.details['status']['after'].astext == AccountStatus.PENDING.value).limit(1))
                if revoked is None:
                    user.status = AccountStatus.ACTIVE.value
            if identity.email_verified:
                user.email = identity.email
            if display_name:
                user.display_name = display_name
            if (settings.bootstrap_user_id is None and bootstrap_eligible(identity)
                    and user.status in (AccountStatus.ACTIVE.value, AccountStatus.PENDING.value)):
                user.role = Role.ADMIN.value
                user.status = AccountStatus.ACTIVE.value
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
            return {"id": str(user.id), "email": user.email, "display_name": user.display_name, "role": current.role.value,
                    "status": current.status.value, "credits": user.credits,
                    "destination": "/product/admin" if current.role == Role.ADMIN else "/product/user"}
