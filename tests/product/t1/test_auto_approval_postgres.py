"""Focused enrollment checks against an isolated PostgreSQL database."""
import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import create_async_engine

from app.persistence.schema import Base
from app.product.admin.schema import AdminSettings  # noqa: F401
from app.product.contracts import AccountStatus, Role, VerifiedIdentity
from app.product.schema import AuditEvent, User
from app.product.users.service import UserService

URL = os.getenv('AUTO_APPROVAL_TEST_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='disposable PostgreSQL required')


def test_auto_approval_lifecycle():
    assert URL.rsplit('/', 1)[-1] == 'autoapproval_test'

    async def run():
        engine = create_async_engine(URL)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        service = UserService(engine, auto_approved_email='tranthienthanh@qnu.edu.vn,nguyenphuocthuan.work@gmail.com')
        lecturer = VerifiedIdentity('google', 'lecturer', 'tranthienthanh@qnu.edu.vn', True)
        owner = VerifiedIdentity('google', 'owner', 'nguyenphuocthuan.work@gmail.com', True)
        for identity in (lecturer, owner):
            principal = await service.resolve(identity)
            assert principal.role == Role.USER and principal.status == AccountStatus.ACTIVE
        assert (await service.resolve(VerifiedIdentity('google', 'other', 'other@example.test', True))).status == AccountStatus.PENDING
        with pytest.raises(HTTPException):
            await service.resolve(VerifiedIdentity('google', 'unverified', owner.email, False))
        async with service.sessions.begin() as session:
            actor = await session.get(User, (await service.resolve(lecturer)).user_id)
            actor_id = actor.id
            for subject, status in [('pending', 'PENDING'), ('disabled', 'DISABLED'), ('removed', 'REMOVED'), ('revoked', 'PENDING')]:
                user = User(id=uuid4(), provider='google', subject=subject, email=owner.email,
                            role='USER', status=status, credits=13, initial_credit_grant=30, created_at=datetime.now(UTC))
                session.add(user)
                if subject == 'revoked':
                    await session.flush()
                    session.add(AuditEvent(id=uuid4(), actor_id=actor_id, subject_id=user.id, action='admin.user.update',
                                           details={'status': {'before': 'ACTIVE', 'after': 'PENDING'}}, created_at=datetime.now(UTC)))
        pending = VerifiedIdentity('google', 'pending', owner.email, True)
        principal = await service.resolve(pending)
        assert principal.status == AccountStatus.ACTIVE and (await service.me(principal))['credits'] == 13
        assert (await service.resolve(pending)).user_id == principal.user_id
        assert (await service.me(principal))['credits'] == 13
        assert (await service.resolve(VerifiedIdentity('google', 'revoked', owner.email, True))).status == AccountStatus.PENDING
        for subject in ('disabled', 'removed'):
            with pytest.raises(HTTPException):
                await service.resolve(VerifiedIdentity('google', subject, owner.email, True))
        legacy = UserService(engine, auto_approved_email='legacy@example.test')
        assert (await legacy.resolve(VerifiedIdentity('google', 'legacy', 'legacy@example.test', True))).status == AccountStatus.ACTIVE
        await engine.dispose()
    asyncio.run(run())
