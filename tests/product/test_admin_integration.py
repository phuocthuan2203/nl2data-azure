"""Admin, settings and measured product lifecycle against disposable PostgreSQL."""
import asyncio
import os
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, Header, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import Action, EngineResult, ExecutionProfile, ResponseContent, RunStatus, TraceSpan, Usage
from app.persistence.store import Store
from app.product.composition import configure_product
from app.product.contracts import VerifiedIdentity
from app.product.identity.easy_auth import IdentityProfile, get_identity
from app.product.users.service import UserService

URL = os.environ.get('T0_ADMIN_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='isolated product admin PostgreSQL required')


def test_admin_http_settings_and_cost():
    assert URL.rsplit('/', 1)[-1] == 'admin_http_test'

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        class Metered:
            async def evidence(self, context, kind, attempts=1):
                now = datetime.now(UTC)
                span = TraceSpan(span_id=uuid4(), run_id=context.run_id, operation='model.invoke',
                                 component='llm', status='success', started_at=now, ended_at=now,
                                 attributes={'kind': kind})
                await store.save_span(span)
                for i in range(attempts):
                    usage = Usage(invocation_id=uuid4(), run_id=context.run_id, span_id=span.span_id,
                                  model=kind, deployment=kind, status='error' if i < attempts - 1 else 'success',
                                  input_tokens=100, output_tokens=10 if kind == 'chat' else None,
                                  cached_tokens=20 if kind == 'chat' else None)
                    await store.save_usage(usage)
            async def start(self, context):
                await self.evidence(context, 'chat', 2)
                await self.evidence(context, 'embedding')
                return EngineResult(run_id=context.run_id, status=RunStatus.WAITING, action=Action.CLARIFY,
                                    response=ResponseContent(message='Clarify'))
            async def resume(self, context):
                await self.evidence(context, 'chat')
                await self.evidence(context, 'chat')
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED, action=Action.REFUSE,
                                    response=ResponseContent(message='Refused'))
        profile = ExecutionProfile(name='test', version='1', model='test', max_clarification_turns=1,
                                   max_correction_attempts=1, sql_timeout_seconds=1, processing_timeout_seconds=5,
                                   knowledge_version='1', data_version='1', prompt_version='1')
        manager = RunManager(store, {'fixture': Metered()}, {'test': profile})
        await manager.open()
        app = FastAPI()
        configure_product(app, manager, db, browser_origin="https://test")
        async def identity(x_test_identity: str = Header(default='')):
            emails = {'admin': 'nguyenphuocthuan.itqnu@gmail.com', 'user': 'u@example.test',
                      'other': 'other@example.test'}
            if x_test_identity not in emails:
                raise HTTPException(401, 'Identity required')
            return IdentityProfile(VerifiedIdentity('google', x_test_identity, emails[x_test_identity], True), x_test_identity.title())
        app.dependency_overrides[get_identity] = identity
        admin, user, other = ({'X-Test-Identity': value} for value in ('admin', 'user', 'other'))
        async def wait(client, rid, status):
            async with asyncio.timeout(5):
                while True:
                    r = await client.get(f'/api/runs/{rid}', headers=user)
                    if r.json()['status'] == status:
                        return
                    await asyncio.sleep(.01)
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url='https://test', headers={'Origin': 'https://test'}) as c:
                admin_me = (await c.get('/api/me', headers=admin)).json()
                assert admin_me['role'] == 'ADMIN' and admin_me['destination'] == '/product/admin'
                cfg = {'admission_enabled': True, 'initial_credits': 7, 'enabled_engines': ['fixture']}
                assert (await c.patch('/api/admin/settings', headers=admin, json=cfg)).status_code == 200
                settings = (await c.get('/api/admin/settings', headers=admin)).json()
                assert all(settings[k] == v for k, v in cfg.items()) and settings['effective_runtime_verified']
                me = (await c.get('/api/me', headers=user)).json()
                assert me['credits'] == 7 and me['display_name'] == 'User'
                assert me['status'] == 'PENDING'
                assert me['destination'] == '/product/user'
                restricted = UserService(db, frozenset({'allowed@example.test'}))
                with pytest.raises(HTTPException) as denied:
                    await restricted.resolve(VerifiedIdentity('google', str(uuid4()), 'unapproved@example.test', True))
                assert denied.value.status_code == 403
                assert (await restricted.resolve(VerifiedIdentity('google', 'user', 'u@example.test', True))).user_id == UUID(me['id'])
                restricted_app = FastAPI()
                configure_product(restricted_app, manager, db, browser_origin='https://test',
                                  allowed_new_emails=frozenset({'allowed@example.test'}))
                restricted_app.dependency_overrides[get_identity] = lambda: IdentityProfile(
                    VerifiedIdentity('google', 'not-registered', 'unknown@example.test', True), None)
                async with AsyncClient(transport=ASGITransport(app=restricted_app), base_url='https://test') as restricted_client:
                    assert (await restricted_client.get('/api/me')).status_code == 403
                assert (await c.get('/api/admin/users', headers=user)).status_code == 403
                assert (await c.patch('/api/admin/users/' + admin_me['id'], headers=admin, json={'role': 'USER'})).status_code == 409
                listing = (await c.get('/api/admin/users', headers=admin)).json()
                assert listing['total'] == 2
                assert any(item['display_name'] == 'User' for item in listing['items'])
                assert (await c.patch('/api/admin/users/' + me['id'], headers=admin, json={'status': 'ACTIVE'})).status_code == 200
                for kind in ('chat', 'embedding'):
                    price = {'provider': 'azure', 'model': kind, 'deployment': kind, 'category': kind,
                             'currency': 'USD', 'billing_unit_tokens': 1000, 'input_rate': '2',
                             'output_rate': '4' if kind == 'chat' else None,
                             'cached_input_rate': '1' if kind == 'chat' else None,
                             'source': 'https://example.test/pricing', 'version': kind + '-v1',
                             'effective_at': '2020-01-01T00:00:00Z', 'region': 'test', 'deployment_type': 'test'}
                    assert (await c.post('/api/admin/prices', headers=admin, json=price)).status_code == 201
                assert len((await c.get('/api/admin/prices', headers=admin)).json()['items']) == 2
                body = {'engine': 'fixture', 'profile': 'test', 'target': 'financial', 'question': 'hi'}
                headers = user | {'Idempotency-Key': 'run-one'}
                response = await c.post('/api/runs', headers=headers, json=body)
                assert response.status_code == 202
                rid = response.json()['run_id']
                await wait(c, rid, 'WAITING')
                assert (await c.post(f'/api/runs/{rid}/clarifications', headers=user, json={'reply': 'yes'})).status_code == 202
                await wait(c, rid, 'COMPLETED')
                usage = (await c.get(f'/api/runs/{rid}/usage', headers=user)).json()
                assert usage['usage']['chat_attempts'] == 4 and usage['usage']['embedding_attempts'] == 1
                assert usage['usage']['retries'] == 1 and usage['usage']['failed_attempts'] == 1
                assert len(usage['attempts']) == 5
                assert sum(Decimal(a['cost']['known_subtotal_usd']) for a in usage['attempts']) == Decimal('1.08')
                assert usage['usage']['by_category']['chat']['input_tokens'] == 400
                assert usage['cost']['completeness'] == 'complete'
                assert Decimal(usage['cost']['known_subtotal_usd']) == Decimal('1.08')
                assert (await c.get(f'/api/runs/{rid}/usage', headers=other)).status_code == 404
                detail = (await c.get(f'/api/admin/runs/{rid}', headers=admin)).json()
                assert detail['cost'] == usage['cost']
                user_evidence = (await c.get(f'/api/runs/{rid}/evidence', headers=user)).json()
                assert detail['execution_evidence'] == user_evidence
                assert detail['execution_evidence']['outcome_summary']['category'] == 'REFUSED'
                assert (await c.get(f'/api/admin/runs/{rid}', headers=user)).status_code == 403
                overview = (await c.get('/api/admin/overview', headers=admin)).json()
                assert overview['questions'] == 1 and Decimal(overview['cost']['known_subtotal_usd']) == Decimal('1.08')
                aggregate = (await c.get('/api/admin/usage', headers=admin)).json()
                assert aggregate['usage']['input_tokens'] == 500
                assert aggregate['usage']['output_tokens'] == 40
                assert aggregate['usage']['input_tokens_completeness'] == 'complete'
                assert aggregate['usage']['output_tokens_completeness'] == 'complete'
                assert aggregate['usage']['by_category']['embedding']['input_tokens'] == 100
                assert aggregate['usage']['by_category']['embedding']['output_tokens'] is None
                assert Decimal(aggregate['cost']['known_subtotal_usd']) == Decimal('1.08')
                assert (await c.get('/api/admin/usage', headers=user)).status_code == 403
                excluded = (await c.get('/api/admin/usage?start=2100-01-01T00:00:00Z', headers=admin)).json()
                assert excluded['questions'] == 0 and excluded['usage']['input_tokens'] is None
                assert excluded['usage']['input_tokens_completeness'] == 'unavailable'
                assert excluded['usage']['output_tokens_completeness'] == 'unavailable'
                # Simulate a historical attempt whose input measurement was not recorded.
                from sqlalchemy import select
                from app.persistence.schema import UsageRow
                from sqlalchemy.ext.asyncio import async_sessionmaker
                async with async_sessionmaker(db, expire_on_commit=False).begin() as session:
                    row = (await session.scalars(select(UsageRow).where(UsageRow.run_id == UUID(rid)))).first()
                    row.data = row.data | {'input_tokens': None}
                partial = (await c.get('/api/admin/usage', headers=admin)).json()
                assert partial['usage']['input_tokens'] == 400
                assert partial['usage']['input_tokens_completeness'] == 'partial'
                assert partial['usage']['output_tokens'] == 40
                assert partial['usage']['output_tokens_completeness'] == 'complete'
                assert (await c.get('/api/admin/costs?group_by=category', headers=admin)).status_code == 200
                listed = (await c.get('/api/admin/runs?outcome=refused&search=hi', headers=admin)).json()
                assert listed['total'] == 1 and listed['items'][0]['question'] == 'hi'
                assert listed['items'][0]['user_display_name'] == 'User'
                assert overview['usage']['by_category']['chat']['input_tokens'] == 400
                assert settings['configuration_source'] == 'persisted'
                target = '/api/admin/users/' + me['id']
                assert (await c.patch(target, headers=admin, json={'credit_delta': 3, 'reason': 'owner grant'})).json()['credits'] == 9
                assert (await c.patch(target, headers=admin, json={'credits': 3})).json()['credits'] == 3
                assert (await c.patch(target, headers=admin, json={'credit_delta': -1})).json()['credits'] == 2
                activity = (await c.get(target + '/credit-activity', headers=admin)).json()['items']
                assert any(event['reason'] == 'owner grant' for event in activity)
                assert any(event['kind'] == 'admission' and event['delta'] == -1 for event in activity)
                assert (await c.get('/api/me/credit-activity', headers=user)).status_code == 200
                assert (await c.patch(target, headers=admin, json={'role': 'ADMIN'})).json()['role'] == 'ADMIN'
                assert (await c.patch(target, headers=admin, json={'status': 'DISABLED'})).status_code == 200
                assert (await c.get('/api/me', headers=user)).status_code == 403
                assert (await c.patch(target, headers=admin, json={'status': 'REMOVED'})).json()['status'] == 'REMOVED'
                assert (await c.get(f'/api/admin/runs/{rid}', headers=admin)).status_code == 200
                assert (await c.post('/runs', data={})).status_code == 404
        finally:
            await manager.close()
            await db.dispose()
    asyncio.run(run())


def test_concurrent_admin_changes_and_admissions():
    from fastapi import HTTPException
    from app.product.admin.service import AdminService
    from app.product.admission.service import AdmissionClosed, ProductAdmission
    from app.product.contracts import AccountStatus, Principal, Role
    from app.product.schema import Settings, User
    from app.product.users.service import UserService
    from app.contracts.models import StartRequest

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        uid = uuid4()
        async with store.sessions.begin() as session:
            session.add(User(id=uid, provider='google', subject=str(uid), role='ADMIN', status='ACTIVE',
                             credits=30, created_at=datetime.now(UTC)))
        actor = Principal(uid, Role.ADMIN, AccountStatus.ACTIVE)
        svc, users = AdminService(db, {'fixture'}), UserService(db)
        class Engine:
            async def start(self, context):
                return EngineResult(run_id=context.run_id, status=RunStatus.COMPLETED, action=Action.REFUSE,
                                    response=ResponseContent(message='no'))
        profile = ExecutionProfile(name='test', version='1', model='test', max_clarification_turns=1,
                                   max_correction_attempts=1, sql_timeout_seconds=1, processing_timeout_seconds=5,
                                   knowledge_version='1', data_version='1', prompt_version='1')
        manager = RunManager(store, {'fixture': Engine()}, {'test': profile})
        await manager.open()
        admission = ProductAdmission(manager)
        request = StartRequest(
            engine='fixture', target='financial', profile='test', question='test')
        try:
            await svc.change_settings(actor, admission_enabled=True, initial_credits=1, enabled_engines=['fixture'])
            user = await users.resolve(VerifiedIdentity('google', str(uuid4()), 'race@example.test', True))
            await svc.change_user(actor, user.user_id, status='ACTIVE')
            results = await asyncio.gather(admission.admit(user, request, 'grant'),
                                           svc.change_user(actor, user.user_id, credit_delta=1))
            assert results[0].run_id and (await users.me(user))['credits'] == 1
            user2 = await users.resolve(VerifiedIdentity('google', str(uuid4()), 'disable@example.test', True))
            await svc.change_user(actor, user2.user_id, status='ACTIVE')
            results = await asyncio.gather(admission.admit(user2, request, 'disable'),
                                           svc.change_user(actor, user2.user_id, status='DISABLED'),
                                           return_exceptions=True)
            assert not isinstance(results[1], Exception)
            assert not isinstance(results[0], Exception) or isinstance(results[0], HTTPException)
            async with store.sessions() as session:
                row = await session.get(User, user2.user_id)
                assert row.status == 'DISABLED'
                assert row.credits == (1 if isinstance(results[0], Exception) else 0)
            user3 = await users.resolve(VerifiedIdentity('google', str(uuid4()), 'switch@example.test', True))
            await svc.change_user(actor, user3.user_id, status='ACTIVE')
            results = await asyncio.gather(admission.admit(user3, request, 'switch'),
                                           svc.change_settings(actor, admission_enabled=False),
                                           return_exceptions=True)
            assert not isinstance(results[1], Exception)
            assert not isinstance(results[0], Exception) or isinstance(results[0], AdmissionClosed)
            async with store.sessions() as session:
                assert not (await session.get(Settings, 1)).admission_enabled
                assert (await session.get(User, user3.user_id)).credits == (1 if isinstance(results[0], Exception) else 0)
            new_identity = VerifiedIdentity('google', str(uuid4()), 'new@example.test', True)
            new_user, _ = await asyncio.gather(users.resolve(new_identity),
                                               svc.change_settings(actor, initial_credits=9))
            assert (await users.me(new_user))['credits'] in (1, 9)
        finally:
            await manager.close()
            await db.dispose()
    asyncio.run(run())
