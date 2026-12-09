"""Independent synthetic retrieval and planner-boundary checks; no provider access."""
import asyncio
import json
from uuid import uuid4

import pytest

from app.contracts.models import KnowledgeItem, RetrievalRequest, RetrievalResult, ExecutionProfile, RunContext
from app.engines.proposed.models import IntentAssessment, Plan
from app.engines.proposed.orchestrator import ProposedOrchestrator
from app.knowledge.graph.retrieval import GraphRetriever, RetrievalConfig
from app.knowledge.graph.store import MemoryGraph
from app.observability.recorder import EvidenceRecorder


def corpus():
    statements = {
        'RULE': ('Calculate net orchard sales excluding cancelled orders', [{'knowledge_id': 'JOIN', 'role': 'prerequisite'}]),
        'JOIN': ('Join orchard orders to growers using grower_id', []),
        'TAX': ('Apply orchard tax only to taxable sales', []),
        'NOISE': ('Maintain greenhouse temperature for seedlings', []),
    }
    vertices = []
    for key, (statement, deps) in statements.items():
        vertices.append({'id': f'orchard:v1:KnowledgeUnit:{key}', 'label': 'KnowledgeUnit',
                         'target': 'orchard', 'version': 'v1', 'properties': {
                             'knowledge_id': key, 'content': {'statement': statement, 'dependencies': deps},
                             'provenance': {'canonical_release': 'v1', 'canonical_file': 'invented', 'knowledge_id': key}}})
    edges = [{'id': 'rule-join', 'label': 'DEPENDS_ON', 'source': 'orchard:v1:KnowledgeUnit:RULE',
              'target': 'orchard:v1:KnowledgeUnit:JOIN', 'properties': {'role': 'prerequisite'}}]
    return MemoryGraph({'target': 'orchard', 'version': 'v1', 'vertices': vertices, 'edges': edges})


class Search:
    def __init__(self, ids):
        self.ids = ids

    async def retrieve(self, request):
        await asyncio.sleep(0)
        return RetrievalResult(items=tuple(KnowledgeItem(knowledge_id=key, content='seed', rank=i,
                               provenance='invented') for i, key in enumerate(self.ids, 1)),
                               queries=(request.question,))


def request():
    return RetrievalRequest(question='Calculate net orchard sales excluding cancelled orders',
                            needs=('net orchard sales', 'taxable orchard sales'), history=(),
                            target='orchard', knowledge_version='v1', max_items=3, token_budget=4000)


def test_synthetic_ranking_dependency_and_determinism():
    async def run():
        graph = GraphRetriever(Search(['NOISE', 'RULE', 'TAX']), corpus(), lambda text: len(text) // 4,
                               RetrievalConfig(items=3))
        first = await graph.retrieve_detailed(request())
        assert first == await graph.retrieve_detailed(request())
        assert {item.knowledge_id for item in first.result.items} == {'RULE', 'JOIN', 'TAX'}
        assert any(row['id'] == 'NOISE' and row['reason'] == 'context_item_budget' for row in first.selection)
        assert any(rel.target_id == 'JOIN' for item in first.result.items for rel in item.relationships)
        assert first.tokens <= request().token_budget
    asyncio.run(run())


def test_empty_search_and_failed_graph_are_distinct():
    class BrokenGraph:
        target, version = 'orchard', 'v1'
        async def get(self, identifier):
            raise RuntimeError('graph unavailable')
        async def edges(self, *args):
            raise AssertionError('unexpected')

    async def run():
        empty = await GraphRetriever(Search([]), corpus(), len).retrieve_detailed(request())
        assert not empty.result.items
        assert any(item.startswith('no_seed:') for item in empty.missing)
        with pytest.raises(RuntimeError, match='graph unavailable'):
            await GraphRetriever(Search(['RULE']), BrokenGraph(), len).retrieve(request())
    asyncio.run(run())


def test_selected_synthetic_evidence_reaches_planner():
    class Store:
        async def save_span(self, span): pass
        async def save_result(self, record, **kwargs): pass
    class Interpreter:
        async def run(self, payload):
            return IntentAssessment(decision='PROCEED', intent='sales',
                                    knowledge_needs=('net orchard sales', 'taxable orchard sales'), reason='fixture')
    class Planner:
        async def run(self, payload):
            self.payload = payload
            return Plan(decision='REFUSE', reason='fixture')

    async def run():
        profile = ExecutionProfile(name='test', version='1', model='fixture', max_clarification_turns=0,
            max_correction_attempts=0, sql_timeout_seconds=1, processing_timeout_seconds=10,
            knowledge_version='v1', data_version='v1', prompt_version='v1')
        ctx = RunContext(run_id=uuid4(), owner_id='owner', engine='proposed', target='orchard',
                         original_question=request().question, profile=profile)
        store, planner = Store(), Planner()
        graph = GraphRetriever(Search(['NOISE', 'RULE', 'TAX']), corpus(), lambda text: len(text) // 4,
                               RetrievalConfig(items=3))
        await ProposedOrchestrator(Interpreter(), planner, graph, None, EvidenceRecorder(store, ctx.run_id),
                                   store, 'orders.grower_id references growers.grower_id').run(ctx)
        items = {item['knowledge_id']: item for item in planner.payload['knowledge']['items']}
        assert set(items) == {'RULE', 'JOIN', 'TAX'}
        assert 'excluding cancelled orders' in json.loads(items['RULE']['content'])['statement']
        assert 'grower_id' in json.loads(items['JOIN']['content'])['statement']
        assert json.loads(items['RULE']['provenance'])['knowledge_id'] == 'RULE'
        assert any(rel['target_id'] == 'JOIN' for rel in items['RULE']['relationships'])
    asyncio.run(run())


@pytest.mark.parametrize('retryable, expected', [(True, 2), (False, 1)])
def test_injected_transport_failures_are_bounded(retryable, expected):
    from app.integrations.search.adapter import _EvidenceTransport
    from app.integrations.search.transport import SearchTransportError

    class Store:
        async def save_span(self, span): self.span = span
    class Transport:
        calls = 0
        async def search(self, body):
            self.calls += 1
            raise SearchTransportError('injected', category='connection', retryable=retryable)
    async def run():
        store, transport = Store(), Transport()
        with pytest.raises(SearchTransportError):
            await _EvidenceTransport(transport, EvidenceRecorder(store, uuid4()), uuid4()).search({})
        assert transport.calls == expected
        assert store.span.status == 'error'
    asyncio.run(run())


def test_transport_receives_remaining_shared_deadline_and_releases_slot():
    from app.application.deadline import run_deadline
    from app.integrations.search.transport import AzureRestTransport

    async def run():
        transport = AzureRestTransport('https://example.com', 'test', lambda: 'fake', timeout_seconds=30)
        observed = []
        def fake(body, timeout):
            observed.append(timeout)
            return {'value': []}
        transport._search = fake
        token = run_deadline.set(asyncio.get_running_loop().time() + 2)
        try:
            assert await transport.search({}) == {'value': []}
            assert 0 < observed[0] <= 2
        finally:
            run_deadline.reset(token)
        token = run_deadline.set(asyncio.get_running_loop().time() - 1)
        try:
            with pytest.raises(TimeoutError):
                await transport.search({})
        finally:
            run_deadline.reset(token)
        assert len(observed) == 1
        assert await transport.search({}) == {'value': []}
    asyncio.run(run())
