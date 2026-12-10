"""Product evidence contract against a designated, pre-migrated disposable database."""

import asyncio
import os
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.application.run_manager import RunManager
from app.contracts.models import (
    Action,
    Column,
    ExecutionProfile,
    ExecutionStatus,
    QueryResult,
    ResultRecord,
    RunContext,
    RunRecord,
    RunStatus,
    SqlOutcome,
    Usage,
)
from app.contracts.typed_values import encode_value
from app.observability.recorder import EvidenceRecorder
from app.persistence.store import Store
from app.product.admission.routes import product_runs_router
from app.product.contracts import AccountStatus, Principal, Role

URL = os.environ.get('T1_EVIDENCE_TEST_URL')
pytestmark = pytest.mark.skipif(not URL, reason='dedicated disposable PostgreSQL required')


def test_owner_scoped_persisted_evidence_for_both_engines():
    url = make_url(URL)
    assert url.host in ('localhost', '127.0.0.1') and url.database == 't1_evidence_test'

    async def run():
        db = create_async_engine(URL)
        store = Store(db)
        manager = RunManager(store, {}, {})
        owner, other = uuid4(), uuid4()
        principal = Principal(owner, Role.USER, AccountStatus.ACTIVE)
        state = {'principal': principal}

        async def get_principal():
            return state['principal']

        app = FastAPI()
        app.include_router(product_runs_router(None, manager, get_principal))
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                for engine in ('baseline', 'proposed'):
                    run_id = uuid4()
                    profile = ExecutionProfile(name='test', version='1', model='fixture',
                        max_clarification_turns=1, max_correction_attempts=2,
                        sql_timeout_seconds=1, processing_timeout_seconds=5,
                        knowledge_version='i1-financial-v1', data_version='fixture', prompt_version='1')
                    ctx = RunContext(run_id=run_id, owner_id=str(owner), engine=engine,
                                     target='financial', original_question='synthetic', profile=profile)
                    now = datetime.now(UTC)
                    await store.save_run(RunRecord(context=ctx, status=RunStatus.PROCESSING,
                                                   created_at=now))
                    recorder = EvidenceRecorder(store, run_id)
                    async with recorder.span('retrieval') as retrieval:
                        retrieval.event('retrieval', {'knowledge_ids': ['K003'],
                            'queries': ['amount', 'correction\nKnowledge need: amount', 'alice@example.com'],
                            'items': [{'knowledge_id': 'K003', 'score': 0.75, 'rank': 1,
                                       'provenance': 'private-marker'}]})
                    async with recorder.span('model.invoke', attributes={'kind': 'chat',
                                             'prompt_id': 'planner'}) as model:
                        await recorder.save_usage(Usage(invocation_id=uuid4(), run_id=run_id,
                            span_id=model.span_id, model='gpt-4.1-mini', deployment='private-marker',
                            status='success', input_tokens=8, output_tokens=3))
                    result_id, candidate_id = uuid4(), uuid4()
                    await store.save_result(ResultRecord(result_id=result_id, run_id=run_id,
                        candidate_id=candidate_id, sql='SELECT total_amount FROM fixture',
                        outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=QueryResult(
                            columns=(Column(name='total_amount', database_type='numeric'),),
                            rows=((encode_value(Decimal('5.00')),),), row_count=1, is_complete=True)),
                        is_final_candidate=True, is_selected=True, is_delivered=True))
                    await store.save_run(RunRecord(context=ctx, status=RunStatus.COMPLETED,
                                                   terminal_action=Action.ANSWER, created_at=now,
                                                   completed_at=datetime.now(UTC)))
                    from app.persistence.schema import Run
                    async with store.sessions.begin() as session:
                        row = await session.get(Run, run_id)
                        row.response = {'message': 'old JSON', 'delivered_result_id': str(result_id)}
                        row.result_reference = result_id
                    original = await manager.evidence(str(owner), run_id)
                    result = await client.get(f'/api/runs/{run_id}/evidence')
                    assert result.status_code == 200
                    payload = result.json()
                    assert 'private-marker' not in result.text
                    assert 'alice@example.com' not in result.text
                    assert payload['usage_summary'] == jsonable_encoder(original.usage_summary)
                    assert payload['durations'] == jsonable_encoder(original.durations)
                    knowledge = next(item for item in payload['timeline'] if item['operation'] == 'retrieval')
                    assert knowledge['events'][0]['data']['items'][0]['id'] == 'K003'
                    assert knowledge['events'][0]['data']['queries'] == ['amount', 'correction\nKnowledge need: amount']
                    answer = await client.get(f'/api/runs/{run_id}')
                    assert answer.status_code == 200
                    assert answer.json()['response']['message'] == 'Total amount: 5.00.'
                    assert payload['usage'][0]['span_id'] == str(model.span_id)
                    state['principal'] = Principal(other, Role.USER, AccountStatus.ACTIVE)
                    assert (await client.get(f'/api/runs/{run_id}/evidence')).status_code == 404
                    state['principal'] = principal
        finally:
            await db.dispose()

    asyncio.run(run())


def test_real_engine_traces_from_synthetic_postgres_run():
    """Inspect persisted Baseline and Proposed runs created by the W4 integration fixture."""
    w4_url = os.environ.get('W4_TEST_DATABASE_URL')
    if not w4_url or not os.environ.get('W4_TEST_PORT'):
        pytest.skip('dedicated W4 PostgreSQL fixture required')
    url = make_url(w4_url)
    assert url.host in ('localhost', '127.0.0.1') and url.database == 'w4_test'

    # Generate the inputs using the real engines and synthetic external transports.
    import importlib.util
    from pathlib import Path

    fixture_path = Path(__file__).resolve().parents[2] / 'integration' / 'test_full_system.py'
    spec = importlib.util.spec_from_file_location('t1_w4_fixture', fixture_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.test_both_engines_http_and_durable_evidence()

    async def run():
        from sqlalchemy import select

        from app.persistence.schema import Run
        from app.product.evidence.presentation import project_evidence

        db = create_async_engine(w4_url)
        store = Store(db)
        manager = RunManager(store, {}, {})
        try:
            async with store.sessions() as session:
                rows = (await session.scalars(select(Run).where(Run.owner_id == 'owner'))).all()
            found = {}
            for row in rows:
                name = row.context['engine']
                if name not in ('baseline', 'proposed'):
                    continue
                raw, _ = await store.get_evidence('owner', row.run_id)
                view = await manager.evidence('owner', row.run_id)
                results = await store.get_candidate_results('owner', row.run_id)
                projected = project_evidence(view, raw, results)
                assert projected['usage_summary'] == view.usage_summary
                assert projected['durations'] == view.durations
                assert projected['timeline']
                assert all('provenance' not in str(event) for node in projected['timeline']
                           for event in node['events'])
                if name == 'proposed' and row.context['original_question'] == 'correction':
                    events = [event['kind'] for node in projected['timeline'] for event in node['events']]
                    assert 'correction' in events and 'validation' in events
                    found['correction'] = True
                found[name] = True
            assert {'baseline', 'proposed', 'correction'} <= found.keys()
        finally:
            await db.dispose()

    asyncio.run(run())
