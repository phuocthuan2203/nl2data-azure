import asyncio
import json

import pytest

from app.contracts.models import KnowledgeItem, RetrievalRequest, RetrievalResult
from app.knowledge.graph.projection import project
from app.knowledge.graph.retrieval import GraphRetriever, RetrievalConfig
from app.knowledge.graph.store import MemoryGraph


class Search:
    def __init__(self, ids):
        self.ids = ids
        self.requests = []

    async def retrieve(self, request):
        self.requests.append(request)
        return RetrievalResult(items=tuple(KnowledgeItem(knowledge_id=id, content="seed", rank=i, provenance="fixture", score=1.0 / i) for i, id in enumerate(self.ids, 1)), queries=(request.question,))


def request(**updates):
    values = dict(question="Original transaction question", history=(), target="financial", knowledge_version="i1-financial-v1", needs=("transaction direction",), max_items=12, token_budget=4000)
    return RetrievalRequest(**(values | updates))


def test_dependency_closure_and_search_context():
    async def run():
        search = Search(["K060"])
        retriever = GraphRetriever(search, MemoryGraph(project()), lambda text: len(text) // 20)
        result = await retriever.retrieve_detailed(request())
        assert {x.knowledge_id for x in result.result.items} == {"K060", "K012", "K002"}
        assert "Original transaction question" in search.requests[0].question
        assert "transaction direction" in search.requests[0].question
        assert any([step["target"].endswith(":K002") for step in path["path"]] == [False, True] for path in result.paths)
        assert any(x.startswith("coverage_unverified:") for x in result.missing)
        assert result.tokens <= 4000
        assert json.loads(next(i.content for i in result.result.items if i.knowledge_id == "K060"))["statement"]
    asyncio.run(run())


def test_budget_fails_closed_and_reports_missing():
    async def run():
        retriever = GraphRetriever(Search(["K060"]), MemoryGraph(project()), len)
        with pytest.raises(ValueError, match="Empty knowledge payload"):
            await retriever.retrieve_detailed(request(token_budget=1))
        limited = GraphRetriever(Search(["K060"]), MemoryGraph(project()), lambda _: 1, RetrievalConfig(candidates=2))
        result = await limited.retrieve_detailed(request())
        assert not result.result.items
        assert any("candidate_or_call_budget" in x for x in result.missing)
    asyncio.run(run())


def test_missing_seed_and_scope_mismatch():
    async def run():
        retriever = GraphRetriever(Search(["K999"]), MemoryGraph(project()), lambda _: 1)
        result = await retriever.retrieve_detailed(request())
        assert not result.result.items
        assert any("missing_graph_vertex" in x for x in result.missing)
        with pytest.raises(ValueError, match="target or release"):
            await retriever.retrieve(request(target="other"))
    asyncio.run(run())


def test_oversized_overview_fails_closed_with_scope_dependency():
    async def run():
        retriever = GraphRetriever(Search(["K105"]), MemoryGraph(project()), lambda _: 1)
        result = await retriever.retrieve_detailed(request())
        assert not result.result.items
        assert "incomplete_seed:K105:context_item_budget" in result.missing
    asyncio.run(run())


def test_district_paths_keep_physical_direction_and_control_hubs():
    async def run():
        graph = MemoryGraph(project())
        retriever = GraphRetriever(Search(["K015", "K023"]), graph, lambda _: 1)
        result = await retriever.retrieve_detailed(request(question="account and client district", needs=("account and client district",)))
        references = [step for path in result.paths for step in path["path"] if step["relation"] == "REFERENCES"]
        constraints = {step["constraint"]["constraint_name"] for step in references}
        assert "account_district_id_fkey" in constraints
        assert "client_district_id_fkey" in constraints
        for step in references:
            constraint = step["constraint"]
            position = step["position"] - 1
            assert step["source"].endswith(f'{constraint["table_name"]}.{constraint["columns"][position]}')
            assert step["target"].endswith(f'{constraint["referenced_table"]}.{constraint["referenced_columns"][position]}')
            assert step["position"] == 1
        assert "shared_column_hub:public.district.district_id" in result.result.limits_reached
        assert not any(step.get("reason") == "query_term_overlap_candidate" and step["target"].endswith("district.district_id") for path in result.paths for step in path["path"])
    asyncio.run(run())


def test_schema_expansion_honours_depth_limit():
    async def run():
        retriever = GraphRetriever(Search(["K015"]), MemoryGraph(project()), lambda _: 1, RetrievalConfig(depth=1))
        result = await retriever.retrieve_detailed(request(question="account district", needs=("account district",)))
        assert any(step["relation"] == "USES_COLUMN" for path in result.paths for step in path["path"])
        assert not any(step["relation"] == "REFERENCES" for path in result.paths for step in path["path"])
    asyncio.run(run())


def test_reverse_mapping_produces_ranked_candidates_without_semantic_edges():
    async def run():
        retriever = GraphRetriever(Search(["K015"]), MemoryGraph(project()), lambda _: 1)
        result = await retriever.retrieve_detailed(request(question="account district", needs=("account district",)))
        assert "K097" in {item.knowledge_id for item in result.result.items}
        assert any(path["seed"] == "K097" and path["path"][-1].get("reason") == "query_term_overlap_candidate" for path in result.paths if path["path"])
        assert all(rel.relation == "depends_on" for item in result.result.items for rel in item.relationships)
    asyncio.run(run())


def test_missing_dependency_edge_is_not_silently_accepted():
    async def run():
        graph = project()
        graph["edges"] = [edge for edge in graph["edges"] if not (edge["label"] == "DEPENDS_ON" and edge["source"].endswith(":K060"))]
        result = await GraphRetriever(Search(["K060"]), MemoryGraph(graph), lambda _: 1).retrieve_detailed(request())
        assert not result.result.items
        assert any("dependency_mismatch:K060" in reason for reason in result.missing)
    asyncio.run(run())


def test_real_tokenizer_fits_required_chain_and_keeps_full_provenance():
    import tiktoken

    async def run():
        tokenizer = tiktoken.get_encoding("cl100k_base")
        result = await GraphRetriever(Search(["K060"]), MemoryGraph(project()), lambda text: len(tokenizer.encode(text))).retrieve_detailed(request())
        assert {item.knowledge_id for item in result.result.items} == {"K060", "K012", "K002"}
        assert result.tokens <= 4000
        assert "authoritative_provenance" in result.provenance["K060"]
        assert json.loads(next(item.provenance for item in result.result.items if item.knowledge_id == "K060"))["knowledge_id"] == "K060"
    asyncio.run(run())


def test_search_seeds_take_priority_over_schema_expansion():
    class SearchByNeed:
        async def retrieve(self, query):
            key = "K015" if "first need" in query.question else "K002"
            item = KnowledgeItem(knowledge_id=key, content="seed", rank=1, provenance="fixture")
            return RetrievalResult(items=(item,), queries=(query.question,))

    async def run():
        retriever = GraphRetriever(SearchByNeed(), MemoryGraph(project()), lambda _: 1, RetrievalConfig(graph_calls=6))
        result = await retriever.retrieve_detailed(request(question="account district", needs=("first need", "second need")))
        assert {item.knowledge_id for item in result.result.items} >= {"K015", "K002"}
        assert "graph_call_budget" in result.result.limits_reached
        assert not any(reason.startswith("incomplete_seed:K002") for reason in result.missing)
    asyncio.run(run())


def test_multi_hop_schema_path_through_disposition_to_account():
    async def run():
        config = RetrievalConfig(depth=5)
        retriever = GraphRetriever(Search(["K023"]), MemoryGraph(project()), lambda _: 1, config)
        result = await retriever.retrieve_detailed(request(question="client disp account", needs=("client disp account",)))
        for path in result.paths:
            constraints = [step["constraint"]["constraint_name"] for step in path["path"] if step["relation"] == "REFERENCES"]
            if "disp_client_id_fkey" in constraints and "disp_account_id_fkey" in constraints:
                assert len(path["path"]) <= 5
                break
        else:
            pytest.fail("Missing client-disp-account path")
    asyncio.run(run())


def test_history_preserves_occurrences_scope_and_latest_active_context():
    from app.knowledge.graph.history import RetrievalHistory

    async def run():
        retriever = GraphRetriever(Search(["K060"]), MemoryGraph(project()), lambda _: 1)
        first = await retriever.retrieve_detailed(request())
        second = await retriever.retrieve_detailed(request(question="clarified", needs=("direction",)))
        initial = RetrievalHistory("financial", "i1-financial-v1")
        prior = initial.append("financial", "i1-financial-v1", first)
        history = prior.append("financial", "i1-financial-v1", second)
        assert initial.active is None and prior.context_version == 1 and history.context_version == 2
        assert history.active == second.result
        assert len(history.by_identity()[("financial", "i1-financial-v1", "K060")]) == 2
        with pytest.raises(ValueError, match="scope mismatch"):
            history.append("other", "i1-financial-v1", first)
    asyncio.run(run())


def test_evidence_wrapper_records_paths_and_missing_for_run():
    from uuid import uuid4

    from app.knowledge.graph.retrieval import EvidenceGraphRetriever
    from app.observability.recorder import EvidenceRecorder

    class Persistence:
        def __init__(self):
            self.spans = []

        async def save_span(self, span):
            self.spans.append(span)

    async def run():
        persistence = Persistence()
        recorder = EvidenceRecorder(persistence, uuid4())
        retriever = GraphRetriever(Search(["K060"]), MemoryGraph(project()), lambda _: 1)
        result = await EvidenceGraphRetriever(retriever, recorder).retrieve(request())
        saved = persistence.spans[-1]
        assert saved.status == "success" and saved.run_id == recorder.run_id
        payload = saved.events[0].payload
        assert set(payload["selected_ids"]) == {"K060", "K012", "K002"}
        assert payload["paths"] and payload["missing"] and payload["seed_evidence"]
        assert result.items
    asyncio.run(run())


def test_history_reuse_revalidates_against_current_graph():
    from app.knowledge.graph.history import RetrievalHistory

    async def run():
        graph = MemoryGraph(project())
        initial = GraphRetriever(Search(["K015"]), graph, lambda _: 1)
        history = RetrievalHistory("financial", "i1-financial-v1")
        history = await history.retrieve_next(initial, request(question="account district", needs=("account district",)))
        later = GraphRetriever(Search([]), graph, lambda _: 1)
        history = await history.retrieve_next(later, request(question="account district", needs=("account district",)))
        assert "K015" in {item.knowledge_id for item in history.active.items}
        assert any(entry["need"] == "history_reuse" and "K015" in entry["selected_seeds"] for entry in history.records[-1].seed_evidence)
        assert len(history.by_identity()[("financial", "i1-financial-v1", "K015")]) == 2
    asyncio.run(run())


def test_budget_counts_rendered_items_and_excludes_diagnostics():
    from app.knowledge.context import knowledge_tokens

    async def run():
        retriever = GraphRetriever(Search(["K060"]), MemoryGraph(project()), len)
        full = await retriever.retrieve_detailed(request(token_budget=100000))
        exact = knowledge_tokens(full.result.items, len)
        assert full.tokens == exact
        accepted = await retriever.retrieve_detailed(request(token_budget=exact))
        assert accepted.result.items == full.result.items
        limited = await retriever.retrieve_detailed(request(token_budget=exact - 1))
        assert not limited.result.items
        assert "context_token_budget" in limited.result.limits_reached
    asyncio.run(run())


def test_history_and_evidence_wrapper_work_together():
    from uuid import uuid4

    from app.knowledge.graph.history import RetrievalHistory
    from app.knowledge.graph.retrieval import EvidenceGraphRetriever
    from app.observability.recorder import EvidenceRecorder

    class Persistence:
        def __init__(self):
            self.spans = []

        async def save_span(self, span):
            self.spans.append(span)

    async def run():
        graph = MemoryGraph(project())
        persistence = Persistence()
        recorder = EvidenceRecorder(persistence, uuid4())
        first = EvidenceGraphRetriever(GraphRetriever(Search(["K015"]), graph, lambda _: 1), recorder)
        history = RetrievalHistory("financial", "i1-financial-v1")
        history = await history.retrieve_next(first, request(question="account district", needs=("account district",)))
        followup = EvidenceGraphRetriever(GraphRetriever(Search([]), graph, lambda _: 1), recorder)
        history = await history.retrieve_next(followup, request(question="account district", needs=("account district",)))
        assert "K015" in {item.knowledge_id for item in history.active.items}
        assert len([span for span in persistence.spans if span.status == "success"]) == 2
        assert any(entry["need"] == "history_reuse" for entry in persistence.spans[-1].events[0].payload["seed_evidence"])
    asyncio.run(run())


def test_many_needs_are_round_robin_bounded_and_report_seed_limit():
    class PerNeedSearch:
        async def retrieve(self, value):
            number = int(value.question.rsplit('need-', 1)[1])
            keys = [f'K{key:03}' for key in range(1 + number * 5, 6 + number * 5)]
            return RetrievalResult(items=tuple(KnowledgeItem(knowledge_id=k, content='seed',
                rank=i, provenance='fixture') for i, k in enumerate(keys[:value.max_items], 1)))
    async def run():
        retriever = GraphRetriever(PerNeedSearch(), MemoryGraph(project()), lambda _: 1)
        needs = tuple(f'need-{i}' for i in range(4))
        result = await retriever.retrieve_detailed(request(needs=needs))
        assert all(len(row['selected_seeds']) == 3 for row in result.seed_evidence)
        assert 'total_seeds' in result.result.limits_reached
        assert result == await retriever.retrieve_detailed(request(needs=needs))
    asyncio.run(run())
