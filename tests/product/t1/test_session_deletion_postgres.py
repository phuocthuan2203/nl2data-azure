"""Soft deletion against a dedicated migrated disposable PostgreSQL database."""
import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, Header
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile, Usage
from app.observability.recorder import EvidenceRecorder
from app.persistence.schema import Run
from app.persistence.store import Store
from app.product.admission.routes import product_runs_router
from app.product.admission.service import ProductAdmission
from app.product.admin import api as admin_api
from app.product.admin.schema import AdminSettings
from app.product.admin.cost import Price
from app.product.admin.service import AdminService
from app.product.contracts import AccountStatus, Principal, Role
from app.product.schema import Admission, Settings, User
from app.web.demo import DemoEngine

URL = os.environ.get('T1_DELETION_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='disposable PostgreSQL required')


def test_session_deletion_end_to_end():
    assert URL.rsplit('/', 1)[-1] == 'deletion_test'

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        owner, other, admin = (uuid4() for _ in range(3))
        principals = {'owner': Principal(owner, Role.USER, AccountStatus.ACTIVE),
                      'other': Principal(other, Role.USER, AccountStatus.ACTIVE),
                      'admin': Principal(admin, Role.ADMIN, AccountStatus.ACTIVE)}
        async with store.sessions.begin() as session:
            session.add(Settings(id=1, admission_enabled=True))
            session.add(AdminSettings(id=1, initial_credits=30, enabled_engines=['fixture']))
            for uid, role in ((owner, 'USER'), (other, 'USER'), (admin, 'ADMIN')):
                session.add(User(id=uid, provider='google', subject=str(uid), role=role,
                    status='ACTIVE', credits=30, created_at=datetime.now(UTC)))
        entered, release = asyncio.Event(), asyncio.Event()
        class Engine(DemoEngine):
            async def start(self, context):
                if context.original_question == 'in-flight':
                    entered.set()
                    await release.wait()
                recorder = EvidenceRecorder(store, context.run_id)
                async with recorder.span('model.invoke', attributes={'kind': 'chat', 'prompt_id': 'baseline.direct'}) as span:
                    await recorder.save_usage(Usage(invocation_id=uuid4(), run_id=context.run_id,
                        span_id=span.span_id, model='gpt-4.1-mini', deployment='fixture', status='success',
                        input_tokens=100, output_tokens=10, cached_tokens=0))
                return await super().start(context)
        profile = ExecutionProfile(name='test', version='1', model='fixture', max_clarification_turns=1,
            max_correction_attempts=1, sql_timeout_seconds=1, processing_timeout_seconds=15,
            knowledge_version='fixture', data_version='fixture', prompt_version='fixture')
        manager = RunManager(store, {'fixture': Engine(store)}, {'test': profile})
        await manager.open()
        app = FastAPI()
        app.state.product_admin_service = AdminService(db, manager.engines, evidence_manager=manager)
        await app.state.product_admin_service.add_price(principals['admin'], Price(
            provider='azure', model='gpt-4.1-mini', deployment='fixture', category='chat', currency='USD',
            billing_unit_tokens=1000, input_rate=Decimal('2'), output_rate=Decimal('4'),
            cached_input_rate=Decimal('1'), source='https://example.test/pricing', version='fixture-price',
            effective_at=datetime.now(UTC) - timedelta(days=1)))
        async def principal(x_test_identity: str = Header(default='owner')):
            return principals[x_test_identity]
        app.dependency_overrides[admin_api.current_principal] = principal
        app.include_router(admin_api.router)
        app.include_router(product_runs_router(ProductAdmission(manager), manager, principal))
        async def wait(client, run_id, status):
            async with asyncio.timeout(5):
                while True:
                    response = await client.get(f'/api/runs/{run_id}')
                    if response.json()['status'] == status:
                        return response.json()
                    await asyncio.sleep(.01)
        async def start(client, question, key):
            result = await client.post('/api/runs', headers={'Idempotency-Key': key}, json={
                'engine': 'fixture', 'target': 'financial', 'profile': 'test', 'question': question})
            assert result.status_code == 202
            return result.json()['run_id']
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                first = await start(client, 'first', 'first')
                await wait(client, first, 'COMPLETED')
                second = await start(client, 'second', 'second')
                await wait(client, second, 'COMPLETED')
                waiting = await start(client, 'clarify', 'waiting')
                await wait(client, waiting, 'WAITING')
                assert (await client.delete(f'/api/runs/{waiting}')).status_code == 409
                active = await start(client, 'in-flight', 'active')
                await asyncio.wait_for(entered.wait(), 5)
                assert (await client.delete(f'/api/runs/{active}')).status_code == 409
                assert (await client.delete(f'/api/runs/{first}', headers={'X-Test-Identity':'other'})).status_code == 404
                assert (await client.get(f'/api/runs/{first}/result')).status_code == 200
                before = (await client.get(f'/api/admin/runs/{first}', headers={'X-Test-Identity':'admin'})).json()
                assert before['usage']['input_tokens'] == 100
                assert Decimal(before['cost']['known_subtotal_usd']) > 0
                simultaneous = await asyncio.gather(*(client.delete(f'/api/runs/{first}') for _ in range(2)))
                assert [r.status_code for r in simultaneous] == [204, 204]
                assert (await client.delete(f'/api/runs/{first}')).status_code == 204
                for suffix in ('', '/result', '/evidence', '/usage'):
                    assert (await client.get(f'/api/runs/{first}{suffix}')).status_code == 404
                for suffix in ('/clarifications', '/abandon'):
                    assert (await client.post(f'/api/runs/{first}{suffix}', json={'reply':'x'})).status_code == 404
                retry = await client.post('/api/runs', headers={'Idempotency-Key':'first'}, json={
                    'engine':'fixture', 'target':'financial', 'profile':'test', 'question':'first'})
                assert retry.status_code == 409
                page1 = (await client.get('/api/runs', params={'limit':2})).json()
                page2 = (await client.get('/api/runs', params={'limit':2, 'offset':page1['next_offset']})).json()
                listed = [x['run_id'] for x in page1['items'] + page2['items']]
                assert first not in listed and set(listed) == {second, waiting, active}
                after = (await client.get(f'/api/admin/runs/{first}', headers={'X-Test-Identity':'admin'})).json()
                assert before['usage'] == after['usage'] and before['cost'] == after['cost']
                assert before['execution_evidence'] == after['execution_evidence']
                async with store.sessions() as session:
                    assert (await session.get(User, owner)).credits == 26
                    assert await session.scalar(select(func.count()).select_from(Admission)) == 4
                    assert await session.get(Run, UUID(first)) is not None
                async with store.sessions.begin() as session:
                    (await session.get(User, owner)).status = 'DISABLED'
                assert (await client.delete(f'/api/runs/{second}')).status_code == 403
                async with store.sessions.begin() as session:
                    (await session.get(User, owner)).status = 'ACTIVE'
                release.set()
                concurrent = await client.delete(f'/api/runs/{active}')
                assert concurrent.status_code in (204, 409)
                if concurrent.status_code == 409:
                    await wait(client, active, 'COMPLETED')
                    assert (await client.delete(f'/api/runs/{active}')).status_code == 204
                assert (await client.get(f'/api/admin/runs/{active}', headers={'X-Test-Identity':'admin'})).status_code == 200
        finally:
            release.set()
            await manager.close()
            await db.dispose()
    asyncio.run(run())


def test_downgrade_cannot_reveal_deleted_sessions():
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    assert URL.rsplit('/', 1)[-1] == 'deletion_test'

    async def run():
        db = create_async_engine(URL)
        owner, run_id = uuid4(), uuid4()
        now = datetime.now(UTC)
        try:
            async with db.begin() as conn:
                await conn.execute(User.__table__.insert().values(
                    id=owner, provider='google', subject=str(owner), role='USER',
                    status='ACTIVE', credits=30, created_at=now))
                await conn.execute(Run.__table__.insert().values(
                    run_id=run_id, owner_id=str(owner), status='COMPLETED', context={}, created_at=now))
                await conn.execute(Admission.__table__.insert().values(
                    user_id=owner, key='rollback-guard', request_hash='fixture',
                    run_id=run_id, deleted_at=now))

            def downgrade(connection):
                config = Config()
                config.set_main_option('script_location', 'migrations')
                config.attributes['connection'] = connection
                command.downgrade(config, '0080_concurrent_run_limit')

            with pytest.raises(DBAPIError, match='Cannot remove session deletion markers'):
                async with db.begin() as conn:
                    await conn.run_sync(downgrade)
            async with db.connect() as conn:
                assert (await conn.execute(text('SELECT version_num FROM alembic_version'))).scalar_one() == '0090_session_soft_delete'
                assert (await conn.execute(select(Admission.deleted_at).where(Admission.run_id == run_id))).scalar_one() is not None
        finally:
            await db.dispose()

    asyncio.run(run())
