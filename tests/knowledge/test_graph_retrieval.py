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
