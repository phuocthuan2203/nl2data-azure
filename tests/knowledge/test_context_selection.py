import asyncio
import json

import pytest
import tiktoken

from app.contracts.models import KnowledgeItem, RetrievalRequest, RetrievalResult
from app.knowledge.context import knowledge_payload, knowledge_tokens
from app.knowledge.graph.projection import project
from app.knowledge.graph.retrieval import GraphRetriever, RetrievalConfig
from app.knowledge.graph.store import MemoryGraph


class Search:
    def __init__(self, ids):
        self.ids = ids

    async def retrieve(self, request):
        return RetrievalResult(items=tuple(KnowledgeItem(knowledge_id=k, content="seed",
            provenance="fixture", rank=i) for i, k in enumerate(self.ids, 1)), queries=(request.question,))


def request(question, needs=(), budget=4000):
    return RetrievalRequest(question=question, history=(), target="financial",
        knowledge_version="i1-financial-v1", needs=needs, max_items=20, token_budget=budget)


def synthetic(rows):
    prefix = "financial:i1-financial-v1:KnowledgeUnit:"
    vertices, edges = [], []
    for key, statement, deps in rows:
        content = {"statement": statement, "classification": "authoritative entity definition / schema-enforced primary-key grain",
                   "dependencies": [{"knowledge_id": dep, "role": role} for dep, role in deps]}
        provenance = {"canonical_release": "fixture", "canonical_file": "fixture", "knowledge_id": key}
        vertices.append({"id": prefix + key, "label": "KnowledgeUnit", "target": "financial",
                         "version": "i1-financial-v1", "properties": {"knowledge_id": key,
                         "content": content, "provenance": provenance}})
        for dep, role in deps:
            edges.append({"id": key + dep, "label": "DEPENDS_ON", "source": prefix + key,
                          "target": prefix + dep, "properties": {"role": role}})
    return MemoryGraph({"target": "financial", "version": "i1-financial-v1", "vertices": vertices, "edges": edges})


def test_rendering_deduplicates_metadata_and_relationships():
    from app.contracts.models import Relationship

    item = KnowledgeItem(knowledge_id="X", content="tri thức", rank=1, provenance="source",
                         relationships=(Relationship(source_id="X", relation="depends_on", target_id="Y"),))
    duplicate = item.model_copy(update={"rank": 2})
    value = knowledge_payload((item, duplicate))
    assert len(value) == 1 and value[0]["relationships"][0]["target_id"] == "Y"
    assert knowledge_tokens((item, duplicate), len) == len(json.dumps(value, ensure_ascii=False))
    with pytest.raises(ValueError, match="Conflicting"):
        knowledge_payload((item, item.model_copy(update={"content": "other"})))


def test_uat_fixture_prefers_relevant_group_and_keeps_prerequisite():
    async def run():
        encoder = tiktoken.encoding_for_model("gpt-4.1-mini")
        result = await GraphRetriever(Search(["K074", "K072", "K104"]), MemoryGraph(project()),
                                      lambda text: len(encoder.encode(text))).retrieve_detailed(
            request("How many clients own an account?"))
        ids = {item.knowledge_id for item in result.result.items}
        assert {"K104", "K005"} <= ids and "K072" not in ids
        assert result.tokens <= 4000
        assert any(x["id"] == "K072" and x["reason"] == "context_token_budget" for x in result.selection)
        assert any(x["id"] == "K104" and x["decision"] == "selected" for x in result.selection)
    asyncio.run(run())


def test_synthetic_later_seed_prerequisite_shared_scope_and_determinism():
    rows = [("A", "airport baggage passenger passenger transit", [("S", "scope limitation only")]),
            ("B", "orchard apple harvest apple harvest", [("S", "scope limitation only"), ("C", "prerequisite")]),
            ("C", "apple harvest prerequisite", []), ("S", "scope limit", [])]
    async def run():
        graph = synthetic(rows)
        retriever = GraphRetriever(Search(["A", "B"]), graph, len, RetrievalConfig(items=12))
        full = await retriever.retrieve_detailed(request("apple harvest", ("apple harvest",), 10000))
        by_id = {item.knowledge_id: item for item in full.result.items}
        assert {"A", "B", "C", "S"} <= set(by_id)
        assert len([i for i in full.result.items if i.knowledge_id == "S"]) == 1
        assert {r.target_id for r in by_id["B"].relationships} == {"C", "S"}
        assert any(step["role"] == "scope limitation only" for p in full.paths for step in p["path"] if step["relation"] == "DEPENDS_ON")
        budget = knowledge_tokens([by_id[k] for k in ("S", "C", "B")], len) + 20
        limited = await retriever.retrieve_detailed(request("apple harvest", ("apple harvest",), budget))
        assert {i.knowledge_id for i in limited.result.items} == {"B", "C", "S"}
        assert limited.tokens <= budget
        assert any(x["id"] == "A" and x["decision"] == "rejected" for x in limited.selection)
        again = await retriever.retrieve_detailed(request("apple harvest", ("apple harvest",), budget))
        assert limited == again
    asyncio.run(run())


def test_multiple_needs_and_deterministic_tie_break():
    rows = [("A", "orchard apple fruit", []), ("B", "river salmon fish", []),
            ("C", "river salmon fish", [])]
    async def run():
        retriever = GraphRetriever(Search(["C", "B", "A"]), synthetic(rows), len)
        result = await retriever.retrieve_detailed(request("fruit and fish", ("orchard apple", "river salmon"), 10000))
        assert {i.knowledge_id for i in result.result.items} == {"A", "B", "C"}
        assert all(any(x["need_overlaps"][i] for x in result.selection if x["decision"] == "selected") for i in (0, 1))
        assert result.selection.index(next(x for x in result.selection if x["id"] == "C")) < result.selection.index(next(x for x in result.selection if x["id"] == "B"))
    asyncio.run(run())


def test_specific_need_is_not_marked_covered_by_one_generic_term():
    rows = [("A", "accounts overview", []),
            ("B", "accounts insurance instructions mapping", [("D", "scope")]),
            ("D", "insurance scope", [])]

    async def run():
        retriever = GraphRetriever(Search(["A", "B"]), synthetic(rows), len)
        query = request("accounts", ("accounts", "accounts insurance instructions"), 10000)
        full = await retriever.retrieve_detailed(query)
        items = {item.knowledge_id: item for item in full.result.items}
        budget = knowledge_tokens([items["D"], items["B"]], len) + 10
        result = await retriever.retrieve_detailed(query.model_copy(update={"token_budget": budget}))
        assert {item.knowledge_id for item in result.result.items} == {"B", "D"}
        assert result.tokens <= budget
        assert any(entry["id"] == "A" and entry["reason"] == "context_token_budget"
                   for entry in result.selection)
    asyncio.run(run())


def test_focused_need_search_recovers_candidate_missing_from_combined_search():
    rows = [("A", "account overview", []),
            ("B", "insurance instruction mapping", [("D", "scope")]),
            ("D", "insurance scope", [])]

    class SearchByQuery:
        def __init__(self):
            self.queries = []

        async def retrieve(self, query):
            self.queries.append(query.question)
            key = "B" if query.question == "insurance instruction mapping" else "A"
            return RetrievalResult(items=(KnowledgeItem(knowledge_id=key, content="seed",
                                   provenance="fixture", rank=1),), queries=(query.question,))

    async def run():
        search = SearchByQuery()
        retriever = GraphRetriever(search, synthetic(rows), len)
        result = await retriever.retrieve_detailed(request("account overview", ("insurance instruction mapping",), 10000))
        assert {item.knowledge_id for item in result.result.items} >= {"B", "D"}
        assert len(search.queries) == 2
        assert result.seed_evidence[0]["queries"] == search.queries
        assert [row["id"] for row in result.seed_evidence[0]["candidates"]] == ["A", "B"]
        assert any(reason.startswith("coverage_unverified:") for reason in result.missing)
    asyncio.run(run())


def test_both_engines_render_and_enforce_the_same_payload():
    from types import SimpleNamespace
    from uuid import uuid4
    from app.contracts.models import ExecutionProfile, RunContext, RunStatus
    from app.engines.baseline.engine import BaselineEngine
    from app.engines.proposed.models import IntentAssessment, Plan
    from app.engines.proposed.orchestrator import ProposedOrchestrator
    from app.observability.recorder import EvidenceRecorder
    from app.knowledge.context import default_count_tokens

    from app.knowledge.documents.projection import project as documents

    canonical = next(doc for doc in documents() if doc["id"] == "K011")
    item = KnowledgeItem(knowledge_id="K011", content=canonical["content"], rank=1,
                         provenance=canonical["provenance"])
    class Store:
        async def save_span(self, span):
            pass
    class Retriever:
        count_tokens = staticmethod(default_count_tokens)
        async def retrieve(self, value):
            return RetrievalResult(items=(item, item), queries=("not knowledge",),
                                   limits_reached=("coverage_unverified",))
    class BaselineModel:
        async def invoke(self, request):
            self.payload = json.loads(request.content.split("INPUT DATA (JSON):\n", 1)[1])
            return SimpleNamespace(content='{"action":"clarify","sql":null,"message":"Which?"}')
    class Interpreter:
        async def run(self, value):
            return IntentAssessment(decision="PROCEED", intent="meaning", knowledge_needs=("meaning",), reason="test")
    class Planner:
        async def run(self, value):
            self.payload = value
            return Plan(decision="CLARIFY", sql=None, reason="Which?")
    async def run():
        profile = ExecutionProfile(name="test", version="1", model="fixture", max_clarification_turns=1,
            max_correction_attempts=0, sql_timeout_seconds=1, processing_timeout_seconds=10,
            knowledge_version="v1", data_version="v1", prompt_version="v1")
        context = RunContext(run_id=uuid4(), owner_id="owner", engine="baseline", target="financial",
                             original_question="meaning?", profile=profile)
        store, baseline_model, planner = Store(), BaselineModel(), Planner()
        baseline = BaselineEngine(store=store, model_factory=lambda _: baseline_model,
            retriever_factory=lambda _: Retriever(), executor=None, schema_by_target={"financial": "schema"})
        assert (await baseline.start(context)).status == RunStatus.WAITING
        proposed = ProposedOrchestrator(Interpreter(), planner, Retriever(), None,
            EvidenceRecorder(store, context.run_id), store, "schema")
        board = await proposed.run(context.model_copy(update={"engine": "proposed"}))
        assert board.stage == "clarify"
        baseline_items = baseline_model.payload["business_knowledge"]
        proposed_items = planner.payload["knowledge"]["items"]
        assert baseline_items == proposed_items == knowledge_payload((item,))
        for payload in (baseline_items, proposed_items):
            content = json.loads(payload[0]["content"])
            assert content["physical_grounding"]["encoded_values"]
            assert "PREVOD Z UCTU" in content["statement"]
            assert "scope" in content and "usage_conditions" in content
        assert default_count_tokens(json.dumps(baseline_items, ensure_ascii=False)) == knowledge_tokens((item, item), default_count_tokens)
        assert planner.payload["knowledge"]["queries"] == ["not knowledge"]
        limited = ProposedOrchestrator(Interpreter(), Planner(), Retriever(), None,
            EvidenceRecorder(store, context.run_id), store, "schema", token_budget=knowledge_tokens((item,), default_count_tokens) - 1)
        assert (await limited.run(context.model_copy(update={"engine": "proposed"}))).stage == "failed:retrieval"
    asyncio.run(run())


def test_distinct_need_queries_and_equal_rank_tie_break_by_id():
    rows = [("A", "orchard apple", []), ("B", "river salmon", []), ("C", "river salmon", [])]
    class NeedsSearch:
        async def retrieve(self, value):
            keys = ("A",) if "orchard" in value.question else ("C", "B")
            return RetrievalResult(items=tuple(KnowledgeItem(knowledge_id=k, content="seed",
                provenance="fixture", rank=1) for k in keys), queries=(value.question,))
    async def run():
        retriever = GraphRetriever(NeedsSearch(), synthetic(rows), len)
        result = await retriever.retrieve_detailed(request("show facts", ("orchard apple", "river salmon"), 10000))
        assert {i.knowledge_id for i in result.result.items} == {"A", "B", "C"}
        chosen = [entry["id"] for entry in result.selection if entry["decision"] == "selected"]
        assert chosen.index("B") < chosen.index("C")
        assert len(result.seed_evidence) == 2
        assert all("show facts" in item["queries"][0] for item in result.seed_evidence)
    asyncio.run(run())


def test_search_candidate_pool_exposes_later_relevant_seeds_and_controls():
    from app.knowledge.context import default_count_tokens, knowledge_payload

    class RankedSearch:
        def __init__(self, ids):
            self.ids = ids
        async def retrieve(self, value):
            items = tuple(KnowledgeItem(knowledge_id=key, content='seed', provenance='fixture', rank=i)
                          for i, key in enumerate(self.ids[:value.max_items], 1))
            return RetrievalResult(items=items)

    async def run():
        graph = MemoryGraph(project())
        scenarios = [
            ('Display each demographic region of districts', ['K034', 'K035', 'K105', 'K037', 'K023'], {'K037'}),
            ('Count accounts with insurance payment instructions', ['K101', 'K107', 'K103', 'K008', 'K093'], {'K008', 'K093'}),
            ('Describe repayment status of loans', ['K007', 'K051', 'K106'], {'K007'}),
            ('Describe incoming transaction operation', ['K011', 'K012', 'K076'], {'K011'}),
        ]
        for question, seeds, expected in scenarios:
            retriever = GraphRetriever(RankedSearch(seeds), graph, default_count_tokens)
            result = await retriever.retrieve_detailed(request(question, (question,)))
            payload = knowledge_payload(result.result.items)
            assert expected <= {item['knowledge_id'] for item in payload}
            assert result.tokens <= 4000
            again = await retriever.retrieve_detailed(request(question, (question,)))
            assert result == again
            for item in payload:
                body = json.loads(item['content'])
                assert 'physical_grounding' in body and 'scope' in body and 'usage_conditions' in body
        incoming = await GraphRetriever(RankedSearch(['K011']), graph, default_count_tokens).retrieve_detailed(
            request('Describe incoming transaction operation'))
        serialized = json.dumps(knowledge_payload(incoming.result.items), ensure_ascii=False)
        assert 'PREVOD Z UCTU' in serialized and 'PREVOD NA UCET' in serialized
        status = await GraphRetriever(RankedSearch(['K007']), graph, default_count_tokens).retrieve_detailed(
            request('Describe repayment status'))
        body = json.loads(status.result.items[0].content)
        assert body['physical_grounding']['encoded_values'] and body['scope'] is not None
    asyncio.run(run())


def test_graph_selected_canonical_facts_reach_planner_and_validator():
    from uuid import uuid4
    from app.contracts.models import ExecutionProfile, RunContext, SqlOutcome, ExecutionStatus, QueryResult
    from app.engines.proposed.models import DIMENSIONS, IntentAssessment, Plan, Validation
    from app.engines.proposed.orchestrator import ProposedOrchestrator
    from app.knowledge.context import default_count_tokens
    from app.observability.recorder import EvidenceRecorder

    class Store:
        async def save_span(self, span):
            pass
        async def save_result(self, record, **kwargs):
            pass
    class Interpreter:
        async def run(self, request):
            return IntentAssessment(decision='PROCEED', intent='incoming operations',
                                    knowledge_needs=('incoming operation',), reason='fixture')
    class Planner:
        async def run(self, request):
            self.request = request
            return Plan(decision='PROCEED', sql='SELECT 1', reason='fixture')
    class Executor:
        async def execute(self, request):
            return SqlOutcome(status=ExecutionStatus.SUCCESS,
                              result=QueryResult(columns=(), rows=(), row_count=0, is_complete=True))
    class Validator:
        async def run(self, request):
            self.request = request
            return Validation(dimension_assessments=tuple({'dimension': d, 'applicability': 'APPLICABLE',
                'evidence': 'fixture'} for d in DIMENSIONS), verdict='ACCEPT', reason='fixture',
                evidence='fixture', correction=None, missing_knowledge=(),
                requirements=({'requirement': 'incoming operation', 'status': 'SUPPORTED', 'evidence': 'fixture'},))
    async def run():
        profile = ExecutionProfile(name='test', version='1', model='fixture', max_clarification_turns=0,
            max_correction_attempts=0, sql_timeout_seconds=1, processing_timeout_seconds=10,
            knowledge_version='i1-financial-v1', data_version='v1', prompt_version='v1')
        ctx = RunContext(run_id=uuid4(), owner_id='owner', engine='proposed', target='financial',
                         original_question='Describe incoming operation', profile=profile)
        store, planner, validator = Store(), Planner(), Validator()
        graph = GraphRetriever(Search(['K011']), MemoryGraph(project()), default_count_tokens)
        board = await ProposedOrchestrator(Interpreter(), planner, graph, Executor(),
            EvidenceRecorder(store, ctx.run_id), store, 'schema', validator=validator).run(ctx)
        assert board.stage == 'validated'
        for consumer in (planner, validator):
            selected = consumer.request['knowledge']['items']
            body = json.loads(next(item['content'] for item in selected if item['knowledge_id'] == 'K011'))
            canonical = next(v for v in project()['vertices'] if v['label'] == 'KnowledgeUnit'
                             and v['properties']['knowledge_id'] == 'K011')['properties']['content']
            assert body['statement'] == canonical['statement']
            assert body['physical_grounding'] == canonical['physical_grounding']
            assert body['scope'] == canonical['scope']
            assert body['usage_conditions'] == canonical['usage_conditions']
    asyncio.run(run())
