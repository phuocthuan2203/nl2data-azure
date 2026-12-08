import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace as NS
from uuid import uuid4

from app.application.measurement import summarize_usage
from app.contracts.models import Column, ExecutionStatus, QueryResult, ResultRecord, SqlOutcome, TraceSpan, Usage
from app.contracts.typed_values import encode_value
from app.response import compose_result


def test_embedding_usage_does_not_hide_known_chat_output():
    run, chat, embedding = uuid4(), uuid4(), uuid4()
    spans = [TraceSpan(span_id=s, run_id=run, operation='model.invoke', component='llm',
                       status='success', started_at=datetime.now(UTC), attributes={'kind': k})
             for s, k in [(chat, 'chat'), (embedding, 'embedding')]]
    usage = [Usage(invocation_id=uuid4(), run_id=run, span_id=chat, model='x', deployment='x',
                   status='success', input_tokens=5, output_tokens=3),
             Usage(invocation_id=uuid4(), run_id=run, span_id=embedding, model='y', deployment='y',
                   status='success', input_tokens=2)]
    summary = summarize_usage(spans, usage)
    assert summary.output_tokens == 3
    assert summary.unknown_output_token_attempts == 0


def test_scalar_response_contains_actual_value():
    run, candidate, result_id = uuid4(), uuid4(), uuid4()
    q = QueryResult(columns=(Column(name='total', database_type='int8'),),
                    rows=((encode_value(42),),), row_count=1, is_complete=True)
    record = ResultRecord(result_id=result_id, run_id=run, candidate_id=candidate, sql='SELECT 42',
        outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=q), is_selected=True,
        is_final_candidate=True, is_delivered=False)
    response = compose_result(run_id=run, candidate_id=candidate, result=record)
    assert '42' in response.message and response.delivered_result_id == result_id


def test_timeout_recovers_within_run_deadline():
    from app.application.deadline import run_deadline
    from app.contracts.models import ModelRequest
    from app.integrations.llm.adapter import AzureModels
    from app.observability.recorder import EvidenceRecorder

    class Store:
        def __init__(self):
            self.spans, self.usage = {}, []
        async def save_span(self, span):
            self.spans[span.span_id] = span
        async def save_usage(self, usage):
            self.usage.append(usage)

    async def check():
        store, run, calls = Store(), uuid4(), []
        async def create(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                await asyncio.sleep(2)
            return NS(choices=[NS(message=NS(content='ok', refusal=None), finish_reason='stop')],
                      usage=NS(prompt_tokens=2, completion_tokens=1, prompt_tokens_details=None))
        client = NS(chat=NS(completions=NS(create=create)))
        model = AzureModels(client, EvidenceRecorder(store, run), max_attempts=2, timeout=30)
        deadline = asyncio.get_running_loop().time() + 1.5
        token = run_deadline.set(deadline)
        try:
            async with asyncio.timeout_at(deadline):
                result = await model.invoke(ModelRequest(run_id=run, prompt_id='validator',
                                                         prompt_version='fixture', content='test'))
        finally:
            run_deadline.reset(token)
        assert result.content == 'ok' and len(calls) == 2
        assert [u.status for u in store.usage] == ['error', 'success']
        assert store.usage[0].output_tokens is None
        events = next(iter(store.spans.values())).events
        assert [e.payload['finish_reason'] for e in events] == [None, 'stop']
    asyncio.run(check())


def test_table_preview_is_ordered_and_bounded():
    run, candidate, result_id = uuid4(), uuid4(), uuid4()
    q = QueryResult(columns=(Column(name='rank', database_type='int8'),),
                    rows=tuple((encode_value(n),) for n in range(12)), row_count=12,
                    is_complete=True)
    record = ResultRecord(result_id=result_id, run_id=run, candidate_id=candidate, sql='SELECT 1',
        outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=q), is_selected=True,
        is_final_candidate=True, is_delivered=False)
    response = compose_result(run_id=run, candidate_id=candidate, result=record)
    assert '[[0], [1], [2]' in response.message and 'preview;' in response.message
    assert response.delivered_result_id == result_id


def test_single_attempt_timeout_and_finish_reason_are_recorded():
    import pytest
    from app.contracts.models import ModelRequest
    from app.integrations.llm.adapter import AzureModels, ModelCallError
    from app.observability.recorder import EvidenceRecorder

    class Store:
        def __init__(self):
            self.spans, self.usage = {}, []
        async def save_span(self, span):
            self.spans[span.span_id] = span
        async def save_usage(self, usage):
            self.usage.append(usage)

    async def check():
        store, run = Store(), uuid4()
        async def slow(**kwargs):
            await asyncio.sleep(1)
        client = NS(chat=NS(completions=NS(create=slow)))
        adapter = AzureModels(client, EvidenceRecorder(store, run), max_attempts=1, timeout=.01)
        request = ModelRequest(run_id=run, prompt_id='validator', prompt_version='v', content='fixture')
        with pytest.raises(ModelCallError) as error:
            await adapter.invoke(request)
        assert error.value.code == 'timeout' and len(store.usage) == 1
        async def truncated(**kwargs):
            return NS(choices=[NS(message=NS(refusal=None, content='{}'), finish_reason='length')],
                      usage=NS(prompt_tokens=2, completion_tokens=4, prompt_tokens_details=None))
        client.chat.completions.create = truncated
        with pytest.raises(ModelCallError):
            await adapter.invoke(request)
        spans = list(store.spans.values())
        assert spans[-1].events[-1].payload['finish_reason'] == 'length'
        assert store.usage[-1].output_tokens == 4
    asyncio.run(check())


def test_proposed_answer_requires_delivered_reference():
    import pytest
    from app.application.run_manager import RunManager
    from app.contracts.models import Action, EngineResult, ResponseContent, RunStatus
    result = EngineResult(run_id=uuid4(), status=RunStatus.COMPLETED, action=Action.ANSWER,
                          response=ResponseContent(message='fixture'))
    with pytest.raises(ValueError, match='delivered result'):
        RunManager._validate_result(NS(run_id=result.run_id, engine='proposed'), result)


def test_synthetic_delivery_http_and_user_display():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import api_router
    from app.contracts.models import Action, ResultView, RunStatus, RunView
    from app.web.routes import web_router

    run, candidate, result_id = uuid4(), uuid4(), uuid4()
    query = QueryResult(columns=(Column(name='rank', database_type='int8'),
                                 Column(name='name', database_type='text')),
        rows=((encode_value(1), encode_value('Alpha')), (encode_value(2), encode_value('Beta'))),
        row_count=2, is_complete=True)
    record = ResultRecord(result_id=result_id, run_id=run, candidate_id=candidate, sql='SELECT 1',
        outcome=SqlOutcome(status=ExecutionStatus.SUCCESS, result=query), is_selected=True,
        is_final_candidate=True, is_delivered=True)
    response = compose_result(run_id=run, candidate_id=candidate, result=record)
    class Manager:
        async def poll(self, owner_id, run_id):
            return RunView(run_id=run_id, owner_id=owner_id, status=RunStatus.COMPLETED,
                           terminal_action=Action.ANSWER, response=response)
        async def result(self, owner_id, run_id):
            return ResultView(run_id=run_id, owner_id=owner_id, result_id=result_id, result=query)
    async def owner():
        return 'fixture'
    app = FastAPI()
    app.include_router(api_router(Manager(), owner))
    app.include_router(web_router(Manager(), owner, engines=['fixture'], targets=['fixture'],
                                  profiles=['fixture']))
    with TestClient(app) as client:
        poll = client.get(f'/api/runs/{run}').json()
        result = client.get(f'/api/runs/{run}/result').json()
        html = client.get(f'/runs/{run}').text
    assert poll['response']['delivered_result_id'] == result['result_id']
    assert [row[1]['value'] for row in result['result']['rows']] == ['Alpha', 'Beta']
    assert html.index('Alpha') < html.index('Beta')
    assert 'Alpha' in poll['response']['message'] and 'Beta' in poll['response']['message']


def test_failed_sql_candidate_remains_available_without_selection():
    from app.application.run_manager import RunManager
    from app.contracts.models import ErrorInfo, RunStatus, RunView

    run, candidate, result_id = uuid4(), uuid4(), uuid4()
    failed = ResultRecord(result_id=result_id, run_id=run, candidate_id=candidate,
        sql='SELECT missing FROM example', outcome=SqlOutcome(status=ExecutionStatus.EXECUTION_ERROR,
        error=ErrorInfo(code='42703', stage='execute', message='sensitive database detail')),
        is_final_candidate=True, is_selected=False, is_delivered=False)
    now = datetime.now(UTC)
    class Store:
        async def get_evidence(self, owner, run_id):
            return [], []
        async def get_run(self, owner, run_id):
            return NS(created_at=now, completed_at=now, status=RunStatus.FAILED,
                      context=NS(engine='baseline', target='fixture', profile=None))
        async def get_selected_result(self, owner, run_id):
            return None
        async def get_candidate_results(self, owner, run_id):
            return [failed]
    manager = RunManager(Store(), {}, {})
    async def poll(owner, run_id):
        return RunView(run_id=run_id, owner_id=owner, status=RunStatus.FAILED)
    manager.poll = poll
    evidence = asyncio.run(manager.evidence('owner', run))
    assert evidence.selected_sql is None and evidence.delivered_result_id is None
    assert evidence.candidates[0].sql == 'SELECT missing FROM example'
    assert evidence.candidates[0].error.code == '42703'
    assert 'sensitive database detail' not in evidence.model_dump_json()
