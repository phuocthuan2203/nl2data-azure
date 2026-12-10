"""Product composition tests against a designated disposable PostgreSQL database."""

import asyncio
import os
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile
from app.main import create_app
from app.persistence.store import Store
from app.product.admin.schema import AdminSettings
from app.product.composition import configure_product
from app.product.contracts import VerifiedIdentity
from app.product.identity.easy_auth import IdentityProfile, get_identity
from app.product.schema import AuditEvent, Settings, User
from app.product.users.api import admin_principal
from app.product.users.service import UserService
from app.web.demo import DemoEngine

URL = os.environ.get("T0_DISPOSABLE_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="disposable PostgreSQL URL required")


async def approve_fixture_user(db, principal):
    from app.product.admin.service import AdminService
    from app.product.contracts import AccountStatus, Principal, Role
    from sqlalchemy.ext.asyncio import async_sessionmaker

    async with async_sessionmaker(db)() as session:
        admin_id = await session.scalar(select(User.id).where(User.role == 'ADMIN', User.status == 'ACTIVE').limit(1))
    await AdminService(db, {'fixture'}).change_user(
        Principal(admin_id, Role.ADMIN, AccountStatus.ACTIVE), principal.user_id, status='ACTIVE')


def test_product_composition_and_transactions():
    assert URL.rsplit("/", 1)[-1] == "t0_test"

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        users = UserService(db)
        with pytest.raises(HTTPException) as denied:
            await users.resolve(VerifiedIdentity("google", str(uuid4()), "unverified@example.test", False))
        assert denied.value.status_code == 401
        public_user = await users.resolve(VerifiedIdentity("google", str(uuid4()), "public@example.test", True))
        assert (await users.me(public_user))["credits"] == 30
        subject = str(uuid4())
        identity = VerifiedIdentity("google", subject, "user@example.test", True)
        principals = await asyncio.gather(*(users.resolve(identity) for _ in range(8)))
        assert len({p.user_id for p in principals}) == 1
        assert (await users.me(principals[0]))["credits"] == 30
        candidates = [VerifiedIdentity("google", str(uuid4()),
                      "nguyenphuocthuan.itqnu@gmail.com", True) for _ in range(2)]
        resolved = await asyncio.gather(*(users.resolve(candidate) for candidate in candidates))
        assert sorted(p.role.value for p in resolved) == ["ADMIN", "USER"]
        bootstrap = candidates[next(i for i, principal in enumerate(resolved) if principal.role == "ADMIN")]
        admin = await asyncio.gather(*(users.resolve(bootstrap) for _ in range(8)))
        assert len({p.user_id for p in admin}) == 1
        assert all(p.role == "ADMIN" for p in admin)
        async with store.sessions.begin() as session:
            assert await session.scalar(select(func.count()).select_from(AuditEvent)) == 1
            assert await session.scalar(select(func.count()).select_from(User).where(User.subject == subject)) == 1
            (await session.get(Settings, 1)).admission_enabled = True
            session.add(AdminSettings(id=1, initial_credits=30, enabled_engines=["fixture"]))
        await approve_fixture_user(db, principals[0])
        profile = ExecutionProfile(name="test", version="1", model="test", max_clarification_turns=1,
                                   max_correction_attempts=1, sql_timeout_seconds=1,
                                   processing_timeout_seconds=5, knowledge_version="1", data_version="1",
                                   prompt_version="1")
        manager = RunManager(store, {"fixture": DemoEngine(store)}, {"test": profile})
        await manager.open()
        app = FastAPI()
        configure_product(app, manager, db, browser_origin="https://test")
        current = [identity]
        async def identity_override():
            if current[0] is None:
                raise HTTPException(401, "Identity required")
            return IdentityProfile(current[0], None)
        app.dependency_overrides[get_identity] = identity_override
        @app.get('/test/admin')
        async def protected(principal=Depends(admin_principal)):
            return {"role": principal.role}
        async def wait_status(client, run_id, expected):
            async with asyncio.timeout(5):
                while True:
                    response = await client.get(f"/api/runs/{run_id}")
                    if response.json().get("status") == expected:
                        return response
                    await asyncio.sleep(.01)
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test", headers={"Origin": "https://test"}) as client:
                current[0] = None
                assert (await client.get('/api/me')).status_code == 401
                current[0] = identity
                assert (await client.get('/test/admin')).status_code == 403
                assert (await client.get('/api/me')).json()['credits'] == 30
                assert (await client.get('/api/runs/engines')).json()['engines'] == ['fixture']
                assert (await client.post('/runs', data={})).status_code == 404
                body = {"engine": "fixture", "target": "financial", "question": "clarify", "profile": "test"}
                invalid = dict(body, target="invalid")
                assert (await client.post('/api/runs', json=invalid, headers={'Idempotency-Key': 'invalid'})).status_code == 422
                first = await client.post('/api/runs', json=body, headers={'Idempotency-Key': 'a'})
                assert first.status_code == 202 and first.headers['X-Credits-Remaining'] == '29'
                run_id = first.json()['run_id']
                retry = await client.post('/api/runs', json=body, headers={'Idempotency-Key': 'a'})
                assert retry.json()['run_id'] == run_id
                assert (await client.post('/api/runs', json=dict(body, question='other'), headers={'Idempotency-Key': 'a'})).status_code == 409
                await wait_status(client, run_id, 'WAITING')
                other = VerifiedIdentity('google', str(uuid4()), 'other@example.test', True)
                current[0] = other
                assert (await client.get(f'/api/runs/{run_id}')).status_code == 404
                assert (await client.get(f'/api/runs/{run_id}/evidence')).status_code == 404
                assert (await client.get(f'/api/runs/{run_id}/result')).status_code == 404
                assert not (await client.get('/api/runs')).json()['items']
                current[0] = identity
                assert (await client.post(f'/api/runs/{run_id}/clarifications', json={'reply': '2020'})).status_code == 202
                await wait_status(client, run_id, 'COMPLETED')
                assert (await client.get(f'/api/runs/{run_id}/result')).status_code == 200
                assert (await client.get(f'/api/runs/{run_id}/evidence')).status_code == 200
                assert (await client.get('/api/me')).json()['credits'] == 29
                assert (await client.get('/api/runs')).json()['items'][0]['run_id'] == run_id
                for question, status, action in [('refuse', 'COMPLETED', 'REFUSE'),
                                                  ('fail', 'FAILED', None)]:
                    response = await client.post('/api/runs', json=dict(body, question=question),
                                                 headers={'Idempotency-Key': question})
                    assert response.status_code == 202
                    finished = await wait_status(client, response.json()['run_id'], status)
                    assert finished.json()['terminal_action'] == action
                assert (await client.get('/api/me')).json()['credits'] == 27
                current[0] = bootstrap
                assert (await client.get('/test/admin')).status_code == 200
                async with store.sessions.begin() as session:
                    user = await session.get(User, principals[0].user_id)
                    user.status = 'DISABLED'
                current[0] = identity
                assert (await client.get('/api/me')).status_code == 403
                assert (await client.get(f'/api/runs/{run_id}')).status_code == 403
                app.dependency_overrides.clear()
                assert (await client.get('/api/me', headers={'x-ms-client-principal': 'forged'})).status_code == 503
        finally:
            await manager.close()
            await db.dispose()
    asyncio.run(run())


def test_production_configuration_fails_closed(monkeypatch):
    monkeypatch.setenv('NL2DATA_RUNTIME_MODE', 'product')
    monkeypatch.delenv('NL2DATA_PRODUCT_IDENTITY_BOUNDARY', raising=False)
    with pytest.raises(ValueError, match='verified Easy Auth'):
        create_app()


def test_queue_backpressure_cancellation_and_recovery(monkeypatch):
    from app.application.run_manager import QueueFull
    from app.contracts.models import Action, EngineResult, ResponseContent, RunStatus, StartRequest
    from app.product.admission.service import ProductAdmission

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        identity = VerifiedIdentity('google', str(uuid4()), 'queue@example.test', True)
        principal = await UserService(db).resolve(identity)
        await approve_fixture_user(db, principal)
        entered = asyncio.Event()
        release = asyncio.Event()
        class Engine:
            async def start(self, context):
                entered.set()
                await release.wait()
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                                    action=Action.REFUSE, response=ResponseContent(message='No'))
        profile = ExecutionProfile(name='test', version='1', model='test', max_clarification_turns=1,
                                   max_correction_attempts=1, sql_timeout_seconds=1,
                                   processing_timeout_seconds=30, knowledge_version='1', data_version='1',
                                   prompt_version='1')
        manager = RunManager(store, {'fixture': Engine()}, {'test': profile}, concurrency=1, queue_capacity=1)
        await manager.open()
        service = ProductAdmission(manager)
        request = StartRequest(engine='fixture', target='financial', question='test', profile='test')
        try:
            first = await service.admit(principal, request, 'first')
            await asyncio.wait_for(entered.wait(), 5)
            second = await service.admit(principal, request, 'second')
            with pytest.raises(QueueFull):
                await service.admit(principal, request, 'third')
            assert (await service.admit(principal, request, 'second')).run_id == second.run_id
            assert (await UserService(db).me(principal))['credits'] == 28
            release.set()
            async with asyncio.timeout(5):
                while (await manager.poll(principal.owner_id, second.run_id)).status != RunStatus.COMPLETED:
                    await asyncio.sleep(.01)
            # Cancellation of the caller does not cancel an in-flight durable operation.
            started, proceed = asyncio.Event(), asyncio.Event()
            async def operation(capacity):
                started.set()
                await proceed.wait()
                return first, False
            caller = asyncio.create_task(manager.admit_persisted(operation))
            await started.wait()
            caller.cancel()
            with pytest.raises(asyncio.CancelledError):
                await caller
            proceed.set()
            async with asyncio.timeout(5):
                while manager.admission.locked():
                    await asyncio.sleep(.01)
            # Simulate a crash after commit before enqueue; retry after restart finds the same run.
            original = manager.queue.put_nowait
            def fail_enqueue(_):
                raise RuntimeError('simulated enqueue crash')
            monkeypatch.setattr(manager.queue, 'put_nowait', fail_enqueue)
            with pytest.raises(RuntimeError, match='requires recovery'):
                await service.admit(principal, request, 'recovery')
            monkeypatch.setattr(manager.queue, 'put_nowait', original)
            await manager.close()
            await manager.open()
            recovered = await service.admit(principal, request, 'recovery')
            async with asyncio.timeout(5):
                while (await manager.poll(principal.owner_id, recovered.run_id)).status != RunStatus.COMPLETED:
                    await asyncio.sleep(.01)
            assert (await UserService(db).me(principal))['credits'] == 27
        finally:
            release.set()
            await manager.close()
            await db.dispose()
    asyncio.run(run())


def test_five_concurrent_independent_runs():
    from app.contracts.models import Action, EngineResult, ResponseContent, RunStatus, StartRequest
    from app.product.admission.service import ProductAdmission

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        principal = await UserService(db).resolve(
            VerifiedIdentity('google', str(uuid4()), 'five@example.test', True))
        await approve_fixture_user(db, principal)
        started = set()
        all_started, sixth_started, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        class Engine:
            async def start(self, context):
                assert not context.interactions
                started.add(context.run_id)
                if len(started) == 5:
                    all_started.set()
                if len(started) == 6:
                    sixth_started.set()
                await release.wait()
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED,
                                    action=Action.REFUSE, response=ResponseContent(message='No'))
        profile = ExecutionProfile(name='test', version='1', model='test', max_clarification_turns=1,
                                   max_correction_attempts=1, sql_timeout_seconds=1,
                                   processing_timeout_seconds=30, knowledge_version='1', data_version='1',
                                   prompt_version='1')
        manager = RunManager(store, {'fixture': Engine()}, {'test': profile}, concurrency=5)
        await manager.open()
        try:
            service = ProductAdmission(manager)
            request = StartRequest(engine='fixture', target='financial', question='test', profile='test')
            views = await asyncio.gather(*(service.admit(principal, request, f'five-{i}') for i in range(5)))
            await asyncio.wait_for(all_started.wait(), 5)
            assert len({view.run_id for view in views}) == len(started) == 5
            sixth = await service.admit(principal, request, 'sixth')
            await asyncio.sleep(0)
            assert sixth.run_id not in started and not sixth_started.is_set()
            assert (await UserService(db).me(principal))['credits'] == 24
            release.set()
            await asyncio.wait_for(sixth_started.wait(), 5)
        finally:
            release.set()
            await manager.close()
            await db.dispose()
    asyncio.run(run())
