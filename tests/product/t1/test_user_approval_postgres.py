"""Approval lifecycle on an explicitly designated disposable PostgreSQL database."""
import asyncio
import os
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import Action, EngineResult, ExecutionProfile, ResponseContent, RunStatus, StartRequest
from app.persistence.store import Store
from app.product.admission.service import ProductAdmission
from app.product.admin.schema import AdminSettings
from app.product.admin.service import AdminService
from app.product.contracts import AccountStatus, Principal, Role, VerifiedIdentity
from app.product.history.service import history
from app.product.schema import Settings, User
from app.product.users.service import UserService

URL = os.environ.get('T1_APPROVAL_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='disposable PostgreSQL required')


def test_approval_migration_enrollment_and_admission():
    assert URL.rsplit('/', 1)[-1] == 't1_approval_test'

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        user_id = UUID('00000000-0000-4000-8000-000000000001')
        admin_id = UUID('00000000-0000-4000-8000-000000000002')
        disabled_id = UUID('00000000-0000-4000-8000-000000000003')
        admin = Principal(admin_id, Role.ADMIN, AccountStatus.ACTIVE)
        users, admin_service = UserService(db), AdminService(db, {'baseline', 'proposed'})
        async with store.sessions.begin() as session:
            user, administrator, disabled = [await session.get(User, key) for key in (user_id, admin_id, disabled_id)]
            assert (user.status, user.credits) == ('PENDING', 17)
            assert (administrator.status, administrator.credits) == ('ACTIVE', 9)
            assert (disabled.status, disabled.credits) == ('DISABLED', 12)
            session.add(Settings(id=1, admission_enabled=True))
            session.add(AdminSettings(id=1, initial_credits=30, enabled_engines=['baseline', 'proposed']))
        pending = await users.resolve(VerifiedIdentity('google', 'new-user', 'new@example.test', True))
        assert pending.status == AccountStatus.PENDING
        assert (await users.me(pending))['credits'] == 30
        bootstrap = await users.resolve(VerifiedIdentity('google', 'bootstrap', 'nguyenphuocthuan.itqnu@gmail.com', True))
        assert bootstrap.role == Role.ADMIN and bootstrap.status == AccountStatus.ACTIVE
        existing = Principal(user_id, Role.USER, AccountStatus.PENDING)
        assert (await history(store.sessions, existing))['items'][0]['question'] == 'Earlier question'
        profile = ExecutionProfile(name='test', version='1', model='test', max_clarification_turns=1,
            max_correction_attempts=1, sql_timeout_seconds=1, processing_timeout_seconds=5,
            knowledge_version='fixture', data_version='fixture', prompt_version='fixture')
        class Fixture:
            async def start(self, context):
                return EngineResult(run_id=context.run_id, status=RunStatus.WAITING, action=Action.CLARIFY,
                                    response=ResponseContent(message='Which?'))
            async def resume(self, context):
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED, action=Action.REFUSE,
                                    response=ResponseContent(message='No'))
        manager = RunManager(store, {'baseline': Fixture(), 'proposed': Fixture()}, {'test': profile})
        await manager.open()
        admission = ProductAdmission(manager)
        try:
            req = StartRequest(engine='baseline', target='financial', question='question', profile='test')
            from fastapi import FastAPI
            from httpx import ASGITransport, AsyncClient
            from app.product.admission.routes import product_runs_router
            from app.product.admin import api as admin_api

            state = {'principal': pending}
            async def current():
                return state['principal']
            app = FastAPI()
            app.state.product_admin_service = admin_service
            app.dependency_overrides[admin_api.current_principal] = current
            app.include_router(admin_api.router)
            app.include_router(product_runs_router(admission, manager, current))
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.get('/api/runs/engines')).status_code == 200
                response = await client.post('/api/runs', json=req.model_dump(), headers={'Idempotency-Key': 'http-denied'})
                assert response.status_code == 403 and response.json()['detail'] == 'Approval required'
                assert (await client.patch(f'/api/admin/users/{pending.user_id}', json={'status': 'ACTIVE'})).status_code == 403
                assert (await client.get('/api/runs/00000000-0000-4000-8000-000000000011/result')).status_code == 404
                state['principal'] = existing
                assert (await client.get('/api/runs/00000000-0000-4000-8000-000000000011/evidence')).status_code == 403
                state['principal'] = admin
                assert (await client.get('/api/admin/users', params={'status': 'PENDING'})).status_code == 200
                assert (await client.patch(f'/api/admin/users/{pending.user_id}', json={'status': 'ACTIVE'})).status_code == 200
            await admin_service.change_user(admin, pending.user_id, status='PENDING')
            for who in (pending, existing):
                with pytest.raises(HTTPException) as denied:
                    await admission.admit(who, req, 'denied')
                assert denied.value.status_code == 403 and denied.value.detail == 'Approval required'
            assert (await users.me(pending))['credits'] == 30
            with pytest.raises(HTTPException) as denied:
                await admin_service.change_user(pending, pending.user_id, status='ACTIVE')
            assert denied.value.status_code == 403
            with pytest.raises(HTTPException):
                await admin_service.change_user(admin, admin_id, status='ACTIVE')
            with pytest.raises(HTTPException):
                await admin_service.change_user(admin, disabled_id, status='PENDING')
            admin_run = await admission.admit(admin, req, 'admin-run')
            assert admin_run.run_id and (await users.me(admin))['credits'] == 8
            await admin_service.change_user(admin, user_id, status='ACTIVE')
            assert (await users.me(Principal(user_id, Role.USER, AccountStatus.ACTIVE)))['credits'] == 17
            assert (await history(store.sessions, existing))['items'][0]['question'] == 'Earlier question'
            await admin_service.change_user(admin, pending.user_id, status='ACTIVE')
            approved = await users.resolve(VerifiedIdentity('google', 'new-user', 'new@example.test', True))
            assert approved.status == AccountStatus.ACTIVE
            views = []
            for engine in ('baseline', 'proposed'):
                views.append(await admission.admit(approved, req.model_copy(update={'engine': engine}), engine))
            async with asyncio.timeout(5):
                while any([(await manager.poll(approved.owner_id, v.run_id)).status != RunStatus.WAITING for v in views]):
                    await asyncio.sleep(.01)
            assert (await users.me(approved))['credits'] == 28
            state['principal'] = approved
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.get(f'/api/runs/{views[0].run_id}/evidence')).status_code == 200
            await admin_service.change_user(admin, pending.user_id, status='PENDING')
            with pytest.raises(HTTPException):
                await admission.admit(approved, req, 'revoked')  # stale active principal
            with pytest.raises(HTTPException):
                await admission.resume(approved, views[0].run_id, 'answer')
            revoked = await users.resolve(VerifiedIdentity('google', 'new-user', 'new@example.test', True))
            assert revoked.status == AccountStatus.PENDING
            assert (await users.me(revoked))['credits'] == 28
            assert len((await history(store.sessions, revoked))['items']) == 2
            state['principal'] = revoked
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                assert (await client.get(f'/api/runs/{views[0].run_id}')).json()['response'] is None
                assert (await client.get(f'/api/runs/{views[0].run_id}/result')).status_code == 403
                assert (await client.get(f'/api/runs/{views[0].run_id}/evidence')).status_code == 403
                assert (await client.get('/api/runs/00000000-0000-4000-8000-000000000011/evidence')).status_code == 404
                assert (await client.post(f'/api/runs/{views[0].run_id}/clarifications', json={'reply': 'yes'})).status_code == 403
        finally:
            await manager.close()
            await db.dispose()
    asyncio.run(run())
