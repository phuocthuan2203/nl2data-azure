from datetime import UTC, datetime
from uuid import uuid4

import pytest
from contextlib import asynccontextmanager
from types import SimpleNamespace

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


def sessions_for(principal):
    class Session:
        async def get(self, model, key):
            return SimpleNamespace(id=principal.user_id, role=principal.role, status=principal.status)
        async def scalar(self, statement):
            return True
    @asynccontextmanager
    async def sessions():
        yield Session()
    return sessions


def test_answer_uses_only_complete_result_values():
    result = QueryResult(columns=(Column(name='customer_count', database_type='int8'),),
                         rows=((encode_value(5369),),), row_count=1, is_complete=True)
    assert answer_message(result) == 'The number of customers is 5,369.'
    other = result.model_copy(update={'columns': (Column(name='unknown', database_type='int8'),)})
    assert answer_message(other) == 'The result is 5,369.'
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
    assert events[1]['data']['selected_ids'] == ['K013']
    assert events[1]['data']['recorded_path_count'] == 1
    assert events[1]['data']['relations'] == []
    assert events[2]['data']['verdict'] == 'ACCEPT'
    assert events[3]['data'] == {'attempt': 1, 'source': 'validator'}
    assert result['selected_sql'] is None and result['candidates'][0]['sql'] is None
    assert safe_sql('SELECT customer_count FROM public_financial.customers') is not None
    assert safe_sql('SELECT * FROM public.account') == 'SELECT * FROM public.account'
    assert safe_sql("SELECT * FROM public.account WHERE account_id = 'private-benchmark-secret'") is None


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
        sessions = staticmethod(sessions_for(principal))
        async def get_evidence(self, owner, run):
            return [raw_span], []
        async def get_candidate_results(self, owner, run):
            return []
    class Manager:
        store = Store()
        async def poll(self, owner, run):
            from app.contracts.models import RunStatus, RunView
            return RunView(run_id=run, owner_id=owner, status=RunStatus.PROCESSING)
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
        store = SimpleNamespace(sessions=sessions_for(principal))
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


def test_canonical_knowledge_and_safe_queries():
    from app.contracts.models import ExecutionProfile
    from app.product.evidence.catalog import public_knowledge

    catalog = public_knowledge()
    assert 'K003' in catalog and catalog['K003']['statement']
    assert 'K001' not in catalog
    now, run = datetime.now(UTC), uuid4()
    profile = ExecutionProfile(name='x', version='1', model='x', max_clarification_turns=0,
        max_correction_attempts=0, sql_timeout_seconds=1, processing_timeout_seconds=2,
        knowledge_version='i1-financial-v1', data_version='1', prompt_version='1')
    span = TraceSpan(span_id=uuid4(), run_id=run, operation='retrieval', component='retrieval',
        status='success', started_at=now, events=(TraceEvent(name='retrieval', occurred_at=now,
            payload={'knowledge_ids': ['K003'], 'queries': ['how many accounts', 'private-secret-marker'],
                     'items': [{'knowledge_id': 'K003', 'score': 0.75, 'rank': 1,
                                'content': 'private-secret-marker', 'provenance': 'private-secret-marker'}]}),))
    evidence = EvidenceView(run_id=run, owner_id='owner', spans=(span,), usage=(), profile=profile)
    event = project_evidence(evidence)['timeline'][0]['events'][0]['data']
    assert event['queries'] == ['how many accounts']
    assert event['items'][0]['statement'] == catalog['K003']['statement']
    assert event['items'][0]['score'] == 0.75
    assert 'private-secret-marker' not in str(event)


def test_usage_and_durations_remain_identical_and_usage_is_linked():
    from decimal import Decimal

    from app.application.measurement import summarize_usage
    from app.contracts.models import DurationSummary, Usage

    now, run, span_id = datetime.now(UTC), uuid4(), uuid4()
    span = TraceSpan(span_id=span_id, run_id=run, operation='model.invoke', component='llm',
        status='success', started_at=now, attributes={'kind': 'chat', 'prompt_id': 'planner'})
    usage = Usage(invocation_id=uuid4(), run_id=run, span_id=span_id, model='gpt-4.1-mini',
        deployment='internal-secret', status='success', input_tokens=12, output_tokens=3,
        duration_ms=100, estimated_cost=Decimal('0.01'), pricing_version='approved-v1')
    summary = summarize_usage([span], [usage])
    durations = DurationSummary(processing_seconds=2.5, queue_wait_seconds=1, complete=True)
    evidence = EvidenceView(run_id=run, owner_id='owner', spans=(span,), usage=(usage,),
                            usage_summary=summary, durations=durations)
    projected = project_evidence(evidence)
    assert projected['usage_summary'] == summary
    assert projected['durations'] == durations
    assert projected['usage'][0]['span_id'] == str(span_id)
    assert projected['usage'][0]['purpose'] == 'Plan a SQL candidate'
    assert 'internal-secret' not in str(projected)


@pytest.mark.anyio
async def test_product_model_summary_links_real_invocation_without_sensitive_content():
    from types import SimpleNamespace as NS

    from app.contracts.models import ModelRequest
    from app.observability.recorder import EvidenceRecorder
    from app.product.evidence.model import ProductEvidenceModels

    class Memory:
        def __init__(self):
            self.spans, self.usages = {}, []

        async def save_span(self, span):
            self.spans[span.span_id] = span

        async def save_usage(self, usage):
            self.usages.append(usage)

    calls = []

    async def create(**kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError('synthetic')
        return NS(choices=[NS(message=NS(content='{"decision":"PROCEED","reason":"private-marker","sql":"SELECT * FROM public_financial.customers"}', refusal=None), finish_reason='stop')],
                  usage=NS(prompt_tokens=7, completion_tokens=4, prompt_tokens_details=None))

    memory, run_id = Memory(), uuid4()
    model = ProductEvidenceModels(NS(chat=NS(completions=NS(create=create))),
                                  EvidenceRecorder(memory, run_id), max_attempts=2)
    request = ModelRequest(run_id=run_id, prompt_id='planner', prompt_version='v1',
                           content='instructions\n{"question":"private-marker","schema":"private-marker"}')
    response = await model.invoke(request)
    summary = next(span for span in memory.spans.values() if span.operation == 'product.model_summary')
    assert summary.parent_span_id == response.usage.span_id
    assert [usage.status for usage in memory.usages] == ['error', 'success']
    assert len({usage.span_id for usage in memory.usages}) == 1
    assert summary.events[0].payload['input_fields'] == ['question', 'schema']
    assert summary.events[0].payload['decision'] == 'PROCEED'
    assert summary.events[0].payload['public_sql'] == 'SELECT * FROM public_financial.customers'
    assert 'private-marker' not in summary.model_dump_json()


def test_public_scalar_and_table_answers_preserve_recorded_values():
    for name, value, expected in [('account_count', 4500, 'accounts'),
                                  ('transaction_count', 15, 'transactions'),
                                  ('loan_count', 7, 'loans')]:
        result = QueryResult(columns=(Column(name=name, database_type='int8'),),
                             rows=((encode_value(value),),), row_count=1, is_complete=True)
        assert answer_message(result) == f'The number of {expected} is {value:,}.'
    table = QueryResult(columns=(Column(name='a', database_type='text'),
                                 Column(name='b', database_type='int8')),
                        rows=((encode_value('one'), encode_value(1)),
                              (encode_value('two'), encode_value(2))),
                        row_count=2, is_complete=True)
    assert answer_message(table) == 'The query returned 2 rows: a: one, b: 1; a: two, b: 2. See the result table for details.'
    assert 'incomplete' in answer_message(table.model_copy(update={'is_complete': False}))


def test_graph_edges_and_untrusted_query_fail_closed():
    now, run = datetime.now(UTC), uuid4()
    span = TraceSpan(span_id=uuid4(), run_id=run, operation='graph_retrieval',
        component='retrieval', status='success', started_at=now, events=(
            TraceEvent(name='graph_retrieval', occurred_at=now, payload={
                'selected_ids': ['K003'], 'queries': ['secretvalue 123456'], 'paths': [
                    {'path': [{'source': 'financial:v:KnowledgeUnit:K003',
                               'target': 'financial:v:KnowledgeUnit:K004', 'relation': 'DEPENDS_ON',
                               'reason': 'secretvalue'}]}]}),))
    evidence = EvidenceView(run_id=run, owner_id='owner', spans=(span,), usage=())
    event = project_evidence(evidence)['timeline'][0]['events'][0]['data']
    assert event['queries'] == []
    assert event['knowledge_edges'] == [{'source_id': 'K003', 'target_id': 'K004',
                                         'relation': 'DEPENDS_ON'}]
    assert 'secretvalue' not in str(event)


def test_long_proposed_timeline_preserves_recorded_parent_order_and_retries():
    from datetime import timedelta

    now, run = datetime.now(UTC), uuid4()
    root = uuid4()
    spans = [TraceSpan(span_id=root, run_id=run, operation='proposed.workflow', component='engine',
                       status='success', started_at=now, events=(
                           TraceEvent(name='correction', occurred_at=now,
                                      payload={'attempt': 1, 'source': 'validator'}),))]
    for i in range(120):
        spans.append(TraceSpan(span_id=uuid4(), run_id=run, parent_span_id=root,
            operation='model.invoke', component='llm', status='success',
            started_at=now + timedelta(milliseconds=i + 1),
            attributes={'prompt_id': 'planner', 'kind': 'chat'}, events=(
                TraceEvent(name='attempt', occurred_at=now + timedelta(milliseconds=i + 1),
                           payload={'attempt': 1, 'status': 'error'}),
                TraceEvent(name='attempt', occurred_at=now + timedelta(milliseconds=i + 2),
                           payload={'attempt': 2, 'status': 'success'}))))
    evidence = EvidenceView(run_id=run, owner_id='owner', spans=tuple(reversed(spans)), usage=(), engine='proposed')
    timeline = project_evidence(evidence)['timeline']
    assert len(timeline) == 121
    assert timeline[0]['id'] == str(root)
    assert all(item['parent_id'] == str(root) for item in timeline[1:])
    assert [e['data']['attempt'] for e in timeline[1]['events']] == [1, 2]
    assert [item['sequence'] for item in timeline] == list(range(1, 122))


def test_canonical_catalog_rejects_tampered_manifest(monkeypatch, tmp_path):
    from app.product.evidence import catalog

    (tmp_path / 'manifest.json').write_text('{}')
    catalog.public_knowledge.cache_clear()
    with monkeypatch.context() as patch:
        patch.setattr(catalog, 'CANONICAL', tmp_path)
        assert catalog.public_knowledge() == {}
    catalog.public_knowledge.cache_clear()
    assert 'K003' in catalog.public_knowledge()
