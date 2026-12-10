"""Product Financial parity preserves Research SQL and role boundaries."""
import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.contracts.models import ExecutionStatus, SqlRequest
from app.contracts.typed_values import decode_value
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor, validate_sql


def test_product_engines_receive_research_schema_and_executor(monkeypatch):
    from app import main
    import app.product.composition
    import app.product.postgres_identity

    captured = {}
    class Manager:
        def __init__(self, store, engines, profiles):
            captured.update(engines=engines)

    for name, value in {
        'NL2DATA_RUNTIME_MODE': 'product', 'NL2DATA_PRODUCT_IDENTITY_BOUNDARY': 'easy-auth-private-ingress',
        'NL2DATA_PRODUCT_ORIGIN': 'https://example.test', 'NL2DATA_SEARCH_MODE': 'hybrid',
        'NL2DATA_GRAPH_MODE': 'cosmos', 'NL2DATA_GREMLIN_CLIENT_FACTORY': 'time:time',
        'NL2DATA_APP_DATABASE_URL': 'postgresql+psycopg://app@localhost/app?sslmode=verify-full',
        'NL2DATA_FINANCIAL_CONNINFO': 'host=localhost dbname=financial user=financial sslmode=verify-full',
        'AZURE_CLIENT_ID': 'fixture-app', 'NL2DATA_FINANCIAL_AZURE_CLIENT_ID': 'fixture-financial',
        'AZURE_OPENAI_ENDPOINT': 'https://example.test', 'AZURE_SEARCH_ENDPOINT': 'https://example.test',
        'AZURE_SEARCH_INDEX': 'fixture',
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(main, 'create_async_engine', lambda *args, **kw: SimpleNamespace())
    monkeypatch.setattr(main, 'ManagedIdentityCredential', lambda **kw: SimpleNamespace())
    monkeypatch.setattr(main, 'SyncManagedIdentityCredential', lambda **kw: SimpleNamespace())
    monkeypatch.setattr(main, 'azure_client', lambda *args: SimpleNamespace())
    monkeypatch.setattr(main, 'RunManager', Manager)
    monkeypatch.setattr(main, 'version', lambda _: 'fixture')
    monkeypatch.setattr(app.product.postgres_identity, 'configure_postgres_identity', lambda *args: None)
    monkeypatch.setattr(app.product.composition, 'configure_product', lambda *args, **kw: None)
    main.create_app()
    research_schema = Path('data/financial/schema/schema.sql').read_text(encoding='utf-8')
    engines = captured['engines']
    assert set(engines) == {'baseline', 'proposed'}
    assert all(engine.schema_by_target['financial'] == research_schema for engine in engines.values())
    assert engines['baseline'].executor is engines['proposed'].executor
    assert isinstance(engines['baseline'].executor, PostgresSqlExecutor)


@pytest.mark.parametrize('sql', [
    "SELECT extract(year FROM date) AS year, count(*) FROM trans GROUP BY 1 ORDER BY 1",
    "SELECT status, count(*) FROM loan GROUP BY status ORDER BY status",
    "SELECT a.district_id, count(*) FROM account a JOIN loan l ON l.account_id=a.account_id WHERE l.amount > 100000 GROUP BY a.district_id",
    "SELECT count(*) FROM client c WHERE EXISTS (SELECT 1 FROM disp d WHERE d.client_id=c.client_id)",
])
def test_research_sql_is_accepted_by_safety_parser(sql):
    validate_sql(sql)


@pytest.mark.skipif(not os.getenv('T4_PARITY_TEST_CONNINFO'), reason='disposable Financial snapshot not configured')
def test_research_queries_and_readonly_role():
    import psycopg
    conninfo = os.environ['T4_PARITY_TEST_CONNINFO']
    executor = PostgresSqlExecutor(ExecutorConfig(target='financial', conninfo=conninfo))
    queries = (
        ("SELECT extract(year FROM date)::int AS year, count(*) FROM trans GROUP BY 1 ORDER BY 1", 1056320),
        ("SELECT status, count(*) FROM loan GROUP BY status ORDER BY status", 682),
        ("SELECT a.district_id, count(*) FROM account a JOIN loan l ON l.account_id=a.account_id WHERE l.amount > 100000 GROUP BY a.district_id", None),
        ("SELECT count(*) FROM client c WHERE EXISTS (SELECT 1 FROM disp d WHERE d.client_id=c.client_id)", 5369),
    )
    for sql, total in queries:
        outcome = asyncio.run(executor.execute(SqlRequest(run_id=uuid4(), target='financial', sql=sql, timeout_seconds=20)))
        assert outcome.status == ExecutionStatus.SUCCESS, outcome.error
        rows = [tuple(decode_value(cell) for cell in row) for row in outcome.result.rows]
        assert rows and outcome.result.is_complete
        if total is not None:
            assert sum(row[-1] for row in rows) == total
    with psycopg.connect(conninfo) as conn:
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conn.execute('DELETE FROM public.account WHERE false')
    with psycopg.connect(conninfo) as conn:
        conn.execute('SET TRANSACTION READ WRITE')
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute('DELETE FROM public.account WHERE false')


@pytest.mark.skipif(not os.getenv('T4_PARITY_TEST_CONNINFO'), reason='disposable Financial snapshot not configured')
def test_both_engine_contracts_execute_research_queries():
    import json
    from app.contracts.models import ExecutionProfile, KnowledgeItem, RetrievalResult, RunContext, RunStatus
    from app.engines.baseline.engine import BaselineEngine
    from app.engines.proposed.agents import make_agents
    from app.engines.proposed.models import IntentAssessment, Plan
    from app.engines.proposed.orchestrator import ProposedOrchestrator
    from app.observability.recorder import EvidenceRecorder

    executor = PostgresSqlExecutor(ExecutorConfig(target='financial', conninfo=os.environ['T4_PARITY_TEST_CONNINFO']))
    profile = ExecutionProfile(name='fixture', version='1', model='fixture', max_clarification_turns=1,
        max_correction_attempts=0, sql_timeout_seconds=20, processing_timeout_seconds=30,
        knowledge_version='fixture', data_version='fixture', prompt_version='fixture')
    schema = Path('data/financial/schema/schema.sql').read_text(encoding='utf-8')
    class Store:
        def __init__(self): self.results, self.spans = {}, {}
        async def save_result(self, record, **kwargs): self.results[record.result_id] = record
        async def save_span(self, span): self.spans[span.span_id] = span
    class Retriever:
        async def retrieve(self, request):
            return RetrievalResult(items=(KnowledgeItem(knowledge_id='K', content='Status is a loan attribute',
                rank=1, provenance='fixture'),))
    class BaselineModel:
        async def invoke(self, request):
            payload = json.loads(request.content.split('INPUT DATA (JSON):\n', 1)[1])
            assert payload['structural_schema'] == schema and payload['business_knowledge']
            return SimpleNamespace(content=json.dumps({'action':'answer', 'message':None,
                'sql':'SELECT status, count(*) FROM loan GROUP BY status ORDER BY status'}))
    class ProposedModel:
        async def invoke_typed(self, request, output_type):
            if output_type is IntentAssessment:
                return IntentAssessment(decision='PROCEED', intent='count transactions by year',
                    knowledge_needs=(), reason='fixture'), None
            assert 'CREATE TABLE public.trans' in request.content
            return Plan(decision='PROCEED', reason='fixture', requirements=('transaction counts by year',),
                sql='SELECT extract(year FROM date)::int, count(*) FROM trans GROUP BY 1 ORDER BY 1'), None
    def ctx(engine):
        return RunContext(run_id=uuid4(), owner_id='fixture', engine=engine, target='financial',
            original_question='Count records by group', profile=profile)
    store = Store()
    baseline = BaselineEngine(store=store, model_factory=lambda _: BaselineModel(),
        retriever_factory=lambda _: Retriever(), executor=executor, schema_by_target={'financial':schema})
    result = asyncio.run(baseline.start(ctx('baseline')))
    assert result.status == RunStatus.COMPLETED
    assert sum(decode_value(row[-1]) for row in store.results[result.result_reference].outcome.result.rows) == 682
    context = ctx('proposed')
    model, proposed_store = ProposedModel(), Store()
    interpreter, planner = make_agents(model, context.run_id)
    board = asyncio.run(ProposedOrchestrator(interpreter, planner, Retriever(), executor,
        EvidenceRecorder(proposed_store, context.run_id), proposed_store, schema).run(context))
    assert board.stage == 'awaiting_validation'
    assert sum(decode_value(row[-1]) for row in board.execution_outcomes[0].outcome.result.rows) == 1056320
