from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.contracts.models import (
    CandidateEvidence,
    Column,
    EvidenceView,
    ExecutionStatus,
    QueryResult,
    TraceEvent,
    TraceSpan,
)
from app.contracts.typed_values import encode_value
from app.product.evidence.presentation import answer_message, project_evidence, safe_sql


def test_answer_uses_only_complete_result_values():
    result = QueryResult(columns=(Column(name='customer_count', database_type='int8'),),
                         rows=((encode_value(5369),),), row_count=1, is_complete=True)
    assert answer_message(result) == 'The number of customers is 5,369.'
    other = result.model_copy(update={'columns': (Column(name='unknown', database_type='int8'),)})
    assert answer_message(other) == 'The query returned 1 row. See the result table for details.'
    empty = QueryResult(columns=result.columns, rows=(), row_count=0, is_complete=True)
    assert answer_message(empty) == 'The query returned 0 rows. See the result table for details.'


def test_projection_drops_nested_internal_payloads_and_unsafe_sql():
    now, run, span_id = datetime.now(UTC), uuid4(), uuid4()
    marker = 'private-benchmark-or-secret-marker'
    span = TraceSpan(span_id=span_id, run_id=run, operation='proposed.workflow',
                     component='engine', status='success', started_at=now, ended_at=now,
                     attributes={'private': marker}, events=(
        TraceEvent(name='retrieval', occurred_at=now, payload={
            'knowledge_ids': ['K012', marker], 'items': [{'content': marker, 'provenance': marker}]}),
        TraceEvent(name='graph_retrieval', occurred_at=now, payload={
            'selected_ids': ['K013'], 'paths': [{'secret': marker}]}),
        TraceEvent(name='validation', occurred_at=now, payload={
            'assessment': {'verdict': 'ACCEPT', 'evidence': marker}}),
        TraceEvent(name='correction', occurred_at=now, payload={
            'attempt': 1, 'source': 'validator', 'feedback': marker}),
    ))
    candidate = CandidateEvidence(candidate_id=uuid4(), result_id=uuid4(), sql='SELECT '+marker,
        status=ExecutionStatus.SUCCESS, is_final_candidate=True, is_selected=True, is_delivered=True)
    evidence = EvidenceView(run_id=run, owner_id='owner', spans=(span,), usage=(),
                            selected_sql='SELECT '+marker, candidates=(candidate,), engine='proposed')
    result = project_evidence(evidence, [span])
    assert marker not in str(result)
    events = result['timeline'][0]['events']
    assert events[0]['data']['retrieved_ids'] == ['K012']
    assert events[1]['data'] == {'selected_ids': ['K013'], 'recorded_path_count': 1, 'relations': []}
    assert events[2]['data']['verdict'] == 'ACCEPT'
    assert events[3]['data'] == {'attempt': 1, 'source': 'validator'}
    assert result['selected_sql'] is None and result['candidates'][0]['sql'] is None
    assert safe_sql('SELECT customer_count FROM public_financial.customers') is not None
    assert safe_sql('SELECT * FROM public.account') is None


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
async def test_product_route_preserves_owner_boundary_and_sanitizes():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.product.admission.routes import product_runs_router
    from app.product.contracts import AccountStatus, Principal, Role

    user, run_id = uuid4(), uuid4()
    principal = Principal(user, Role.USER, AccountStatus.ACTIVE)
    now = datetime.now(UTC)
    raw_span = TraceSpan(span_id=uuid4(), run_id=run_id, operation='retrieval', component='retrieval',
        status='success', started_at=now, events=(TraceEvent(name='retrieval', occurred_at=now,
            payload={'knowledge_ids': ['K012'], 'items': [{'content': 'sensitive-marker'}]}),))

    class Store:
        async def get_evidence(self, owner, run):
            return [raw_span], []
        async def get_candidate_results(self, owner, run):
            return []
    class Manager:
        store = Store()
        async def evidence(self, owner, run):
            if run != run_id or owner != principal.owner_id:
                raise LookupError()
            return EvidenceView(run_id=run, owner_id=owner, spans=(), usage=())
    async def get_principal():
        return principal
    app = FastAPI()
    app.include_router(product_runs_router(None, Manager(), get_principal))
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
        response = await client.get(f'/api/runs/{run_id}/evidence')
        assert response.status_code == 200
        assert 'sensitive-marker' not in response.text
        assert response.json()['timeline'][0]['events'][0]['data']['retrieved_ids'] == ['K012']
        response = await client.get(f'/api/runs/{uuid4()}/evidence')
        assert response.status_code == 404


@pytest.mark.anyio
async def test_poll_presents_delivered_answer_and_checks_owner():
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.contracts.models import Action, ResponseContent, ResultView, RunStatus, RunView
    from app.product.admission.routes import product_runs_router
    from app.product.contracts import AccountStatus, Principal, Role

    principal = Principal(uuid4(), Role.USER, AccountStatus.ACTIVE)
    run_id, result_id = uuid4(), uuid4()
    result = QueryResult(columns=(Column(name='customer_count', database_type='int8'),),
                         rows=((encode_value(5369),),), row_count=1, is_complete=True)

    class Manager:
        async def poll(self, owner, requested):
            if owner != principal.owner_id or requested != run_id:
                raise LookupError()
            return RunView(run_id=run_id, owner_id=owner, status=RunStatus.COMPLETED,
                           terminal_action=Action.ANSWER,
                           response=ResponseContent(message='old JSON', delivered_result_id=result_id))

        async def result(self, owner, requested):
            assert owner == principal.owner_id and requested == run_id
            return ResultView(run_id=run_id, owner_id=owner, result_id=result_id, result=result)

    async def get_principal():
        return principal

    app = FastAPI()
    app.include_router(product_runs_router(None, Manager(), get_principal))
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
        response = await client.get(f'/api/runs/{run_id}')
        assert response.status_code == 200
        assert response.json()['response']['message'] == 'The number of customers is 5,369.'
        assert (await client.get(f'/api/runs/{uuid4()}')).status_code == 404
