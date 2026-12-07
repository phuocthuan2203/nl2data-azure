import asyncio
import copy
import json

import pytest

from app.integrations.gremlin.adapter import ADD_EDGE, ADD_VERTEX, EDGES, VERTICES, CosmosGremlinGraph, compare
from app.knowledge.graph.projection import project


class FixtureTransport:
    def __init__(self):
        self.vertices = {}
        self.edges = {}
        self.writes = 0

    async def submit(self, query, bindings):
        p = bindings["p"]
        if query == VERTICES:
            return copy.deepcopy([v for v in self.vertices.values() if v["properties"]["partition"][0]["value"] == p])
        if query == EDGES:
            return copy.deepcopy([e for e in self.edges.values() if self.vertices[e["outV"]]["properties"]["partition"][0]["value"] == p])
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
