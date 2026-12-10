"""Approved price initialization and evidence-backed estimate, using disposable PostgreSQL."""
import asyncio
import os
import subprocess
import sys
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from app.application.run_manager import RunManager
from app.product.composition import configure_product
from app.product.admin.api import current_principal

from app.contracts.models import TraceSpan, Usage
from app.persistence.schema import Run, Span, UsageRow
from app.persistence.store import Store
from app.product.admin.cost import estimate_run
from app.product.admin.initial_prices import INITIAL_PRICES, install_initial_prices
from app.product.admin.initial_settings import initialize_settings
from app.product.admin.service import AdminService
from app.product.contracts import AccountStatus, Principal, Role
from app.product.schema import Admission, Settings, User

URL = os.environ.get('T0_PRICE_DATABASE_URL')
pytestmark = pytest.mark.skipif(not URL, reason='isolated product price PostgreSQL required')


def test_install_and_estimate():
    assert URL.rsplit('/', 1)[-1] == 'price_test'
    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        uid, run_id = uuid4(), uuid4()
        principal = Principal(uid, Role.ADMIN, AccountStatus.ACTIVE)
        now = datetime.now(UTC)
        context = {'run_id': str(run_id), 'owner_id': str(uid), 'engine': 'fixture', 'target': 'financial',
                   'original_question': 'fixture', 'profile': {'name': 'x', 'version': '1', 'model': 'x',
                   'max_clarification_turns': 1, 'max_correction_attempts': 1, 'sql_timeout_seconds': 1,
                   'processing_timeout_seconds': 1, 'knowledge_version': '1', 'data_version': '1',
                   'prompt_version': '1'}}
        async with store.sessions.begin() as session:
            session.add(User(id=uid, provider='google', subject=str(uid), role='ADMIN', status='ACTIVE',
                             credits=30, created_at=now))
            await session.flush()
            session.add(Settings(id=1, admission_enabled=True, bootstrap_user_id=uid))
        try:
            assert await initialize_settings(db, uid)
            assert not await initialize_settings(db, uid)
            settings_service = AdminService(db, {'baseline', 'proposed'})
            configured = await settings_service.settings(principal)
            assert configured['initial_credits'] == 30 and configured['enabled_engines'] == ['baseline', 'proposed']
            await settings_service.change_settings(principal, admission_enabled=False)
            assert not await initialize_settings(db, uid)
            assert not (await settings_service.settings(principal))['admission_enabled']
            cli_env = os.environ.copy()
            cli_env['NL2DATA_APP_DATABASE_URL'] = URL
            result = subprocess.run([sys.executable, '-m', 'app.product.admin.initial_prices',
                                     '--actor-id', str(uid)], env=cli_env, capture_output=True, text=True,
                                    check=True)
            assert 'Initialized 2 approved price records' in result.stdout
            installs = await asyncio.gather(install_initial_prices(db, uid), install_initial_prices(db, uid))
            assert installs == [0, 0]
            async with store.sessions.begin() as session:
                session.add(Run(run_id=run_id, owner_id=str(uid), status='COMPLETED', context=context,
                                terminal_action='REFUSE', created_at=now, completed_at=now))
                await session.flush()
                session.add(Admission(user_id=uid, key='one', request_hash='0' * 64, run_id=run_id))
                spans, usages = [], []
                for category, model, deployment, inp, cached, out in (
                    ('chat', 'gpt-4.1-mini-2025-04-14', 'gpt-4.1-mini', 10000, 2000, 1000),
                    ('embedding', 'text-embedding-3-small', 'text-embedding-3-small', 5000, None, None)):
                    span = TraceSpan(span_id=uuid4(), run_id=run_id, operation='model.invoke', component='llm',
                                     status='success', started_at=now, ended_at=now, attributes={'kind': category})
                    usage = Usage(invocation_id=uuid4(), run_id=run_id, span_id=span.span_id, model=model,
                                  deployment=deployment, status='success', input_tokens=inp,
                                  output_tokens=out, cached_tokens=cached)
                    spans.append(span)
                    usages.append(usage)
                    session.add(Span(span_id=span.span_id, run_id=run_id, data=span.model_dump(mode='json')))
                    await session.flush()
                    session.add(UsageRow(invocation_id=usage.invocation_id, run_id=run_id,
                                         span_id=span.span_id, data=usage.model_dump(mode='json')))
            detail = await AdminService(db, {'fixture'}).run_detail(principal, run_id)
            cost = detail['cost']
            assert cost['currency'] == 'USD' and cost['completeness'] == 'complete'
            assert cost['chat_usd'] == Decimal('0.0050')
            assert cost['embedding_usd'] == Decimal('0.0001')
            assert cost['known_subtotal_usd'] == Decimal('0.0051')
            assert {p['verification_status'] for p in cost['provenance']} == {'region_verified', 'cross_region_reference'}
            assert (await AdminService(db, {'fixture'}).overview(principal))['cost']['known_subtotal_usd'] == Decimal('0.0051')
            app = FastAPI()
            configure_product(app, RunManager(store, {}, {}), db, browser_origin="https://test")
            app.dependency_overrides[current_principal] = lambda: principal
            async with AsyncClient(transport=ASGITransport(app=app), base_url='https://test', headers={'Origin': 'https://test'}) as client:
                response = await client.get(f'/api/runs/{run_id}/usage')
                assert response.status_code == 200
                payload = response.json()['cost']
                assert Decimal(payload['known_subtotal_usd']) == Decimal('0.0051')
                assert payload['currency'] == 'USD'
                assert {item['verification_status'] for item in payload['provenance']} == {'region_verified', 'cross_region_reference'}
            duplicate = estimate_run(run_id, spans, usages + [usages[0]], list(INITIAL_PRICES), evidence_complete=True)
            assert duplicate.known_subtotal_usd == Decimal('0.0051')
            unknown = usages[0].model_copy(update={'deployment': 'unknown-deployment'})
            assert estimate_run(run_id, spans, [unknown, usages[1]], list(INITIAL_PRICES), evidence_complete=True).completeness == 'partial'
            assert estimate_run(run_id, [], [], list(INITIAL_PRICES), evidence_complete=True).completeness == 'unknown'
        finally:
            await db.dispose()
    asyncio.run(run())
