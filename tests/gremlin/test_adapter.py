import asyncio
import copy
import json

import pytest

from app.integrations.gremlin.adapter import (
    ADD_EDGE, ADD_VERTEX, EDGES, VERTICES, GET_VERTEX, GET_IN_EDGES, GET_OUT_EDGES,
    COUNT_VERTICES, COUNT_EDGES,
    CosmosGremlinGraph, CosmosTraversal, compare,
)
from app.knowledge.graph.projection import project
from app.integrations.gremlin.tool import verify_traversal
from app.integrations.gremlin.search_smoke import verify_search_graph


class FixtureTransport:
    def __init__(self):
        self.vertices = {}
        self.edges = {}
        self.writes = 0

    async def submit(self, query, bindings):
        if query == COUNT_VERTICES:
            return [len(self.vertices)]
        if query == COUNT_EDGES:
            return [len(self.edges)]
        p = bindings["p"]
        if query == VERTICES:
            return copy.deepcopy([v for v in self.vertices.values() if v["properties"]["partition"][0]["value"] == p])
        if query == EDGES:
            return copy.deepcopy([e for e in self.edges.values() if self.vertices[e["outV"]]["properties"]["partition"][0]["value"] == p])
        if query == GET_VERTEX:
            vertex = self.vertices.get(bindings["id"])
            return copy.deepcopy([vertex] if vertex and vertex["properties"]["partition"][0]["value"] == p else [])
        if query in (GET_OUT_EDGES, GET_IN_EDGES):
            key = "outV" if query == GET_OUT_EDGES else "inV"
            return copy.deepcopy([e for e in self.edges.values() if e[key] == bindings["id"] and e["label"] == bindings["label"]][:bindings["n"]])
        self.writes += 1
        if query == ADD_VERTEX:
            assert bindings["id"] not in self.vertices
            self.vertices[bindings["id"]] = {"id": bindings["id"], "label": bindings["label"], "properties": {"partition": [{"value": p}], "payload": [{"value": bindings["payload"]}]}}
        elif query == ADD_EDGE:
            assert bindings["id"] not in self.edges
            assert bindings["source"] in self.vertices and bindings["destination"] in self.vertices
            self.edges[bindings["id"]] = {"id": bindings["id"], "label": bindings["label"], "outV": bindings["source"], "inV": bindings["destination"], "properties": {"payload": bindings["payload"]}}
        else:
            raise AssertionError(query)
        return []


async def check_ingestion_exact_readback_and_idempotence():
    graph, transport = project(), FixtureTransport()
    adapter = CosmosGremlinGraph(transport, graph["target"], graph["version"])
    counts = await adapter.ingest(graph)
    assert sum(counts["vertices"].values()) == 143
    assert sum(counts["edges"].values()) == 415
    assert transport.writes == 558
    compare(graph, await adapter.read())
    await adapter.ingest(graph)
    assert transport.writes == 558


async def check_detects_property_and_endpoint_changes_without_writing():
    graph, transport = project(), FixtureTransport()
    adapter = CosmosGremlinGraph(transport, graph["target"], graph["version"])
    await adapter.ingest(graph)
    edge = next(iter(transport.edges.values()))
    edge["inV"] = edge["outV"]
    with pytest.raises(ValueError, match="edges mismatch"):
        await adapter.ingest(graph)
    assert transport.writes == 558
    edge["inV"] = next(e["target"] for e in graph["edges"] if e["id"] == edge["id"])
    vertex = next(iter(transport.vertices.values()))
    payload = json.loads(vertex["properties"]["payload"][0]["value"])
    payload["properties"]["tampered"] = True
    vertex["properties"]["payload"][0]["value"] = json.dumps(payload)
    with pytest.raises(ValueError, match="vertices mismatch"):
        await adapter.ingest(graph)


def test_ingestion():
    asyncio.run(check_ingestion_exact_readback_and_idempotence())


def test_mismatch():
    asyncio.run(check_detects_property_and_endpoint_changes_without_writing())


def test_dedicated_graph_detects_other_partitions():
    async def check():
        graph, transport = project(), FixtureTransport()
        adapter = CosmosGremlinGraph(transport, graph["target"], graph["version"])
        await adapter.ingest(graph)
        await adapter.assert_dedicated(await adapter.read())
        transport.vertices["other"] = {"id": "other", "label": "foreign",
                                       "properties": {"partition": [{"value": "other"}]}}
        with pytest.raises(ValueError, match="vertices count"):
            await adapter.assert_dedicated(await adapter.read())
        assert transport.writes == 558
    asyncio.run(check())


def test_resumes_partial_ingestion_and_rejects_bad_scope():
    async def check():
        graph, transport = project(), FixtureTransport()
        adapter = CosmosGremlinGraph(transport, graph["target"], graph["version"])
        await adapter.ingest(graph)
        removed = next(iter(transport.edges))
        del transport.edges[removed]
        await adapter.ingest(graph)
        assert transport.writes == 559
        broken = copy.deepcopy(graph)
        broken["edges"][0]["target"] = "missing"
        with pytest.raises(ValueError, match="endpoint"):
            await adapter.ingest(broken)
        assert transport.writes == 559
        broken = copy.deepcopy(graph)
        broken["vertices"][0]["version"] = "different"
        with pytest.raises(ValueError, match="scope"):
            await adapter.ingest(broken)
    asyncio.run(check())


def test_bounded_gremlin_traversal():
    async def check():
        graph, transport = project(), FixtureTransport()
        adapter = CosmosGremlinGraph(transport, graph["target"], graph["version"])
        await adapter.ingest(graph)
        traversal = CosmosTraversal(transport, graph["target"], graph["version"])
        node = next(v for v in graph["vertices"] if v["id"].endswith(":K060"))
        assert await traversal.get(node["id"]) == node
        edges, truncated = await traversal.edges(node["id"], "DEPENDS_ON", "out", 1)
        assert not truncated and len(edges) == 1 and edges[0]["target"].endswith(":K012")
        hub = next(e["target"] for e in graph["edges"] if e["label"] == "USES_COLUMN" and e["target"].endswith(":public.district.district_id"))
        edges, truncated = await traversal.edges(hub, "USES_COLUMN", "in", 2)
        assert len(edges) == 2 and truncated
        with pytest.raises(ValueError, match="scope"):
            await traversal.get("other:wrong:KnowledgeUnit:K060")
    asyncio.run(check())


def test_traversal_verifier_rejects_missing_or_modified_dependencies():
    async def check():
        graph, transport = project(), FixtureTransport()
        await CosmosGremlinGraph(transport, graph["target"], graph["version"]).ingest(graph)
        traversal = CosmosTraversal(transport, graph["target"], graph["version"])
        report = await verify_traversal(traversal, graph)
        assert [(item["source"], item["target"]) for item in report["dependencies"]] == [
            ("K060", "K012"), ("K012", "K002")
        ]
        edge = next(edge for edge in transport.edges.values()
                    if edge["outV"].endswith(":K060") and edge["inV"].endswith(":K012"))
        edge["properties"]["payload"] = json.dumps({"role": "wrong"})
        with pytest.raises(ValueError, match="dependencies mismatch"):
            await verify_traversal(traversal, graph)
    asyncio.run(check())


def test_search_and_gremlin_adapters_execute_retrieval_together():
    from uuid import uuid4

    from app.contracts.models import EmbeddingResponse, Interaction, RetrievalRequest, Usage
    from app.integrations.search.adapter import AzureSearchRetriever, SearchConfig
    from app.knowledge.documents.projection import project as document_projection
    from app.knowledge.graph.retrieval import GraphRetriever

    class SearchTransport:
        def __init__(self):
            self.bodies = []

        async def search(self, body):
            self.bodies.append(body)
            doc = next(doc for doc in document_projection() if doc["id"] == "K060")
            return {"value": [{**doc, "embedding_model": "text-embedding-3-small", "@search.score": 1.0}]}

    class Embedder:
        async def embed(self, request):
            return EmbeddingResponse(vectors=((0.1, 0.2, 0.3),), usage=Usage(
                invocation_id=uuid4(), run_id=request.run_id, span_id=uuid4(),
                model="fixture", deployment="fixture", status="ok"))

    async def check():
        graph, transport = project(), FixtureTransport()
        await CosmosGremlinGraph(transport, graph["target"], graph["version"]).ingest(graph)
        search_transport = SearchTransport()
        search = AzureSearchRetriever(search_transport, Embedder(), uuid4(), lambda _: 1, config=SearchConfig(dimensions=3))
        retrieval = GraphRetriever(search, CosmosTraversal(transport, graph["target"], graph["version"]), lambda _: 1)
        request = RetrievalRequest(question="transaction direction", history=(Interaction(clarification="Which?", reply="withdrawal"),), target="financial", knowledge_version="i1-financial-v1", needs=("outgoing transaction",), max_items=12, token_budget=4000)
        result = await retrieval.retrieve_detailed(request)
        assert {item.knowledge_id for item in result.result.items} == {"K060", "K012", "K002"}
        assert "transaction direction" in search_transport.bodies[0]["search"]
        assert "outgoing transaction" in search_transport.bodies[0]["search"]
        assert "withdrawal" in search_transport.bodies[0]["search"]
        assert search_transport.bodies[0]["vectorQueries"][0]["vector"] == [0.1, 0.2, 0.3]
        assert any(len(path["path"]) == 2 and path["path"][-1]["target"].endswith(":K002") for path in result.paths)
        report = await verify_search_graph(search, CosmosTraversal(transport, graph["target"], graph["version"]), lambda _: 1)
        assert "K060" in report["seed_evidence"][0]["selected_seeds"]
        assert {"K060", "K012", "K002"}.issubset(report["selected_ids"])
        assert any(len(path["path"]) == 2 for path in report["dependency_paths"])
    asyncio.run(check())


def test_search_smoke_fails_when_no_seed_is_returned():
    from app.contracts.models import RetrievalResult

    class EmptySearch:
        async def retrieve(self, request):
            return RetrievalResult(items=())

    async def check():
        graph = project()
        traversal = CosmosTraversal(FixtureTransport(), graph["target"], graph["version"])
        with pytest.raises(ValueError, match="graph-resolved seed"):
            await verify_search_graph(EmptySearch(), traversal, lambda _: 1)

    asyncio.run(check())


def test_live_tool_runs_ingest_traversal_and_search_in_one_session(monkeypatch, capsys):
    import sys
    from contextlib import asynccontextmanager
    from types import SimpleNamespace

    from app.contracts.models import KnowledgeItem, RetrievalResult
    from app.integrations.gremlin import tool

    class Client:
        def __init__(self):
            self.transport = FixtureTransport()
            self.closed = False

        def submit(self, query, bindings):
            rows = asyncio.run(self.transport.submit(query, bindings))
            return SimpleNamespace(all=lambda: SimpleNamespace(result=lambda: rows))

        def close(self):
            self.closed = True

    class Search:
        async def retrieve(self, request):
            return RetrievalResult(items=(KnowledgeItem(knowledge_id="K060", content="synthetic",
                                                        rank=1, provenance="synthetic"),))

    client = Client()
    monkeypatch.setitem(sys.modules, "synthetic_live_factory", SimpleNamespace(create=lambda: client))

    @asynccontextmanager
    async def search_context():
        yield Search(), lambda _: 1

    monkeypatch.setattr(tool, "azure_search", search_context)
    asyncio.run(tool.run("live", "synthetic_live_factory:create"))
    report = json.loads(capsys.readouterr().out)
    assert sum(report["counts_by_label"]["vertices"].values()) == 143
    assert sum(report["counts_by_label"]["edges"].values()) == 415
    assert report["embedding_inputs"] == 1
    assert {"K060", "K012", "K002"}.issubset(report["search_graph"]["selected_ids"])
    assert client.closed


def test_installed_driver_and_graphson_v2_compatibility():
    from importlib.metadata import version
    from gremlin_python.driver.client import Client
    from gremlin_python.driver.request import RequestMessage
    from gremlin_python.driver.serializer import GraphSONSerializersV2d0
    from uuid import uuid4

    assert version("gremlinpython") == "3.8.2"
    serializer = GraphSONSerializersV2d0()
    assert callable(serializer.serialize_message) and callable(Client.submit)
    wire = serializer.serialize_message(str(uuid4()), RequestMessage("", "eval", {
        "gremlin": GET_VERTEX, "bindings": {"p": "financial:v1", "id": "financial:v1:K1"}}))
    assert wire.startswith(b"!application/vnd.gremlin-v2.0+json")
    assert b"bindings" in wire and b"financial:v1:K1" in wire and b"g.V([p, id])" in wire
