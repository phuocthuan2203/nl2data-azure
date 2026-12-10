"""User lifecycle and runtime settings against disposable PostgreSQL."""
import asyncio
import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import Action, EngineResult, ExecutionProfile, ResponseContent, RunStatus, StartRequest
from app.persistence.store import Store
from app.product.admission.routes import product_runs_router
from app.product.admission.service import ProductAdmission
from app.product.admin.schema import AdminSettings
from app.product.admin.service import AdminService
from app.product.contracts import AccountStatus, Principal, Role, VerifiedIdentity
from app.product.schema import Settings, User
from app.product.users.service import UserService

URL = os.environ.get('T1_REFINEMENT_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='disposable PostgreSQL required')


def test_enrollment_suspension_settings_and_concurrency():
    assert URL.rsplit('/', 1)[-1] == 'refinement_test'

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        admin_id, existing_id = uuid4(), uuid4()
        async with store.sessions.begin() as session:
            session.add(Settings(id=1, admission_enabled=True))
            session.add(AdminSettings(id=1, initial_credits=30, enabled_engines=['baseline', 'proposed']))
            for uid, role, credits in ((admin_id, 'ADMIN', 30), (existing_id, 'USER', 11)):
                session.add(User(id=uid, provider='google', subject=str(uid), role=role,
                                 status='ACTIVE', credits=credits, created_at=datetime.now(UTC)))
        admin = Principal(admin_id, Role.ADMIN, AccountStatus.ACTIVE)
        settings = AdminService(db, {'baseline', 'proposed'})
        from app.product.admin import api as admin_api
        admin_app = FastAPI()
        admin_app.state.product_admin_service = settings
        admin_app.dependency_overrides[admin_api.current_principal] = lambda: admin
        admin_app.include_router(admin_api.router)
        async with AsyncClient(transport=ASGITransport(app=admin_app), base_url='http://test') as client:
            response = await client.patch('/api/admin/settings', json={'initial_credits': 7, 'concurrent_run_limit': 1})
            assert response.status_code == 200
            assert (await client.get('/api/admin/settings')).json()['concurrent_run_limit'] == 1
        assert (await settings.settings(admin))['concurrent_run_limit'] == 1
        async with store.sessions() as session:
            assert (await session.get(User, existing_id)).credits == 11
        users = UserService(db, auto_approved_email='lecturer@example.test')
        identity = VerifiedIdentity('google', 'lecturer-subject', 'lecturer@example.test', True)
        lecturer = await users.resolve(identity)
        assert lecturer.role == Role.USER and lecturer.status == AccountStatus.ACTIVE
        assert (await users.me(lecturer))['credits'] == 7
        assert (await users.resolve(identity)).user_id == lecturer.user_id
        assert (await users.me(lecturer))['credits'] == 7
        ordinary = await users.resolve(VerifiedIdentity('google', 'ordinary', 'LECTURER@example.test', True))
        assert ordinary.status == AccountStatus.PENDING and (await users.me(ordinary))['credits'] == 7
        with pytest.raises(HTTPException):
            await users.resolve(VerifiedIdentity('google', 'unverified', 'lecturer@example.test', False))
        await settings.change_user(admin, ordinary.user_id, status='ACTIVE')
        assert (await users.resolve(VerifiedIdentity('google', 'ordinary', 'LECTURER@example.test', True))).status == AccountStatus.ACTIVE
        starts, release = [], asyncio.Event()
        class Engine:
            async def start(self, context):
                starts.append(context.engine)
                await release.wait()
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED, action=Action.REFUSE,
                                    response=ResponseContent(message='No'))
        profile = ExecutionProfile(name='test', version='1', model='test', max_clarification_turns=1,
            max_correction_attempts=1, sql_timeout_seconds=1, processing_timeout_seconds=5,
            knowledge_version='fixture', data_version='fixture', prompt_version='fixture')
        manager = RunManager(store, {'baseline': Engine(), 'proposed': Engine()}, {'test': profile})
        manager.product_concurrency_settings = True
        await manager.open()
        admission = ProductAdmission(manager)
        try:
            request = StartRequest(engine='baseline', target='financial', question='Question', profile='test')
            first = await admission.admit(lecturer, request, 'first')
            async with asyncio.timeout(5):
                while len(starts) < 1:
                    await asyncio.sleep(.01)
            second = await admission.admit(lecturer, request.model_copy(update={'engine': 'proposed'}), 'second')
            await asyncio.sleep(.3)
            assert starts == ['baseline']
            assert (await manager.poll(lecturer.owner_id, second.run_id)).status == RunStatus.QUEUED
            await settings.change_settings(admin, concurrent_run_limit=2)
            async with asyncio.timeout(5):
                while len(starts) < 2:
                    await asyncio.sleep(.01)
            assert set(starts) == {'baseline', 'proposed'}
            assert (await settings.settings(admin))['concurrent_run_limit'] == 2
            await settings.change_user(admin, lecturer.user_id, status='DISABLED')
            with pytest.raises(HTTPException):
                await users.resolve(identity)
            with pytest.raises(HTTPException):
                await admission.admit(lecturer, request, 'after-suspension')
            with pytest.raises(HTTPException):
                await admission.resume(lecturer, first.run_id, 'reply')
            app = FastAPI()
            app.include_router(product_runs_router(admission, manager, lambda: lecturer))
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                for path in (f'/api/runs/{first.run_id}', f'/api/runs/{first.run_id}/result', f'/api/runs/{first.run_id}/evidence'):
                    assert (await client.get(path)).status_code == 403
                assert (await client.post(f'/api/runs/{first.run_id}/clarifications', json={'reply': 'yes'})).status_code == 403
                assert (await client.post('/api/runs', json=request.model_dump(), headers={'Idempotency-Key':'blocked'})).status_code == 403
            async with store.sessions() as session:
                assert (await session.get(User, lecturer.user_id)).credits == 5
            await settings.change_user(admin, lecturer.user_id, status='ACTIVE')
            assert (await users.resolve(identity)).status == AccountStatus.ACTIVE
            assert (await users.me(lecturer))['credits'] == 5
            release.set()
            async with asyncio.timeout(5):
                while (await manager.poll(lecturer.owner_id, first.run_id)).status != RunStatus.COMPLETED:
                    await asyncio.sleep(.01)
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.get(f'/api/runs/{first.run_id}')).status_code == 200
            await settings.change_user(admin, lecturer.user_id, status='PENDING')
            assert (await users.resolve(identity)).status == AccountStatus.PENDING
            assert (await users.me(lecturer))['credits'] == 5
            await settings.change_user(admin, lecturer.user_id, status='REMOVED')
            with pytest.raises(HTTPException):
                await users.resolve(identity)
        finally:
            release.set()
            await manager.close()
            await db.dispose()
    asyncio.run(run())
