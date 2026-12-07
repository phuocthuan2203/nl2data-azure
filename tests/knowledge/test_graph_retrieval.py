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
        result = await retriever.retrieve_detailed(request(token_budget=1))
        assert not result.result.items
        assert "context_token_budget" in result.result.limits_reached
        assert any(x.startswith("incomplete_seed:K060") for x in result.missing)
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


def test_overview_scope_is_retained_and_omitted_dependencies_reported():
    async def run():
        retriever = GraphRetriever(Search(["K105"]), MemoryGraph(project()), lambda _: 1)
        result = await retriever.retrieve_detailed(request())
        assert {item.knowledge_id for item in result.result.items} == {"K105", "K042"}
        overview = next(item for item in result.result.items if item.knowledge_id == "K105")
        assert [item["knowledge_id"] for item in json.loads(overview.content)["dependencies"]] == ["K042"]
        assert any(item.startswith("overview_dependency_not_selected:K105:") for item in result.missing)
        assert any(step["role"] == "scope limitation only" for path in result.paths for step in path["path"])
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
            assert step["source"].endswith(f'{step["constraint"]["table_name"]}.district_id')
            assert step["target"].endswith("district.district_id")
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
