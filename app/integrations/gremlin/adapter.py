"""Scoped Gremlin graph ingestion and exact readback, using an injected client."""

import asyncio
import json
from collections import Counter
from typing import Protocol

VERTICES = "g.V().has('partition', p)"
EDGES = "g.V().has('partition', p).outE()"
COUNT_VERTICES = "g.V().count()"
COUNT_EDGES = "g.E().count()"
ADD_VERTEX = "g.addV(label).property('id', id).property('partition', p).property('payload', payload)"
ADD_EDGE = ("g.V([p, source]).addE(label).to(g.V([p, destination]))"
            ".property('id', id).property('payload', payload)")


class Transport(Protocol):
    async def submit(self, query: str, bindings: dict) -> list: ...


class DriverTransport:
    """Wrap a caller-owned gremlin-python Client; never constructs credentials."""

    def __init__(self, client):
        self.client = client

    async def submit(self, query: str, bindings: dict) -> list:
        return await asyncio.to_thread(lambda: self.client.submit(query, bindings=bindings).all().result())


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _vertex(row, partition):
    props = row["properties"]
    if set(props) != {"partition", "payload"}:
        raise ValueError("Unexpected vertex properties")
    # Cosmos vertex properties are lists of {id, value} objects.
    def value(name):
        items = props[name]
        if not isinstance(items, list) or len(items) != 1:
            raise ValueError(f"Invalid vertex property: {name}")
        return items[0]["value"]
    if value("partition") != partition:
        raise ValueError("Vertex partition mismatch")
    payload = json.loads(value("payload"))
    if set(payload) != {"target", "version", "properties"}:
        raise ValueError("Invalid vertex payload")
    return {"id": row["id"], "label": row["label"], **payload}


def _edge(row):
    if set(row["properties"]) != {"payload"}:
        raise ValueError("Unexpected edge properties")
    payload = json.loads(row["properties"]["payload"])
    return {"id": row["id"], "label": row["label"], "source": row["outV"],
            "target": row["inV"], "properties": payload}


def _by_id(items):
    result = {item["id"]: item for item in items}
    if len(result) != len(items):
        raise ValueError("Duplicate graph identity in readback")
    return result


def compare(expected, actual, allow_missing=False):
    """Compare every vertex, edge, endpoint and property, not only totals."""
    if (expected["target"], expected["version"]) != (actual["target"], actual["version"]):
        raise ValueError("Graph scope mismatch")
    missing = {}
    for kind in ("vertices", "edges"):
        wanted, found = _by_id(expected[kind]), _by_id(actual[kind])
        extra = found.keys() - wanted.keys()
        changed = [key for key in found.keys() & wanted.keys() if found[key] != wanted[key]]
        missing[kind] = sorted(wanted.keys() - found.keys())
        if extra or changed or (missing[kind] and not allow_missing):
            raise ValueError(f"{kind} mismatch: extra={sorted(extra)}, changed={sorted(changed)}, missing={missing[kind]}")
    return missing


class CosmosGremlinGraph:
    """A single target/release partition; no cross-scope operations or deletion."""

    def __init__(self, transport: Transport, target: str, version: str):
        if not target or not version or ':' in target or ':' in version:
            raise ValueError("Invalid graph scope")
        self.transport, self.target, self.version = transport, target, version
        self.partition = f"{target}:{version}"

    async def read(self):
        bindings = {"p": self.partition}
        vertices = [_vertex(row, self.partition) for row in await self.transport.submit(VERTICES, bindings)]
        edges = [_edge(row) for row in await self.transport.submit(EDGES, bindings)]
        graph = {"target": self.target, "version": self.version, "vertices": vertices, "edges": edges}
        _by_id(vertices)
        _by_id(edges)
        if any(v["target"] != self.target or v["version"] != self.version for v in vertices):
            raise ValueError("Vertex scope mismatch")
        return graph

    async def assert_dedicated(self, scoped_graph):
        """Reject other partitions before using an exclusively dedicated graph."""
        for query, kind in ((COUNT_VERTICES, "vertices"), (COUNT_EDGES, "edges")):
            result = await self.transport.submit(query, {})
            if (len(result) != 1 or isinstance(result[0], bool)
                    or not isinstance(result[0], int) or result[0] != len(scoped_graph[kind])):
                raise ValueError(f"Dedicated graph {kind} count does not match scoped readback")

    async def ingest(self, graph):
        if (graph["target"], graph["version"]) != (self.target, self.version):
            raise ValueError("Graph scope mismatch")
        vertices, edges = _by_id(graph["vertices"]), _by_id(graph["edges"])
        if any(v["target"] != self.target or v["version"] != self.version for v in vertices.values()):
            raise ValueError("Vertex scope mismatch")
        if any(e["source"] not in vertices or e["target"] not in vertices for e in edges.values()):
            raise ValueError("Edge endpoint missing from projection")
        existing = await self.read()
        missing = compare(graph, existing, allow_missing=True)
        for identifier in missing["vertices"]:
            node = vertices[identifier]
            payload = {k: node[k] for k in ("target", "version", "properties")}
            await self.transport.submit(ADD_VERTEX, {"p": self.partition, "id": identifier,
                                        "label": node["label"], "payload": _json(payload)})
        for identifier in missing["edges"]:
            edge = edges[identifier]
            await self.transport.submit(ADD_EDGE, {"p": self.partition, "id": identifier,
                                        "label": edge["label"], "source": edge["source"],
                                        "destination": edge["target"], "payload": _json(edge["properties"])})
        result = await self.read()
        compare(graph, result)
        return {"vertices": dict(Counter(v["label"] for v in result["vertices"])),
                "edges": dict(Counter(e["label"] for e in result["edges"]))}


GET_VERTEX = "g.V([p, id])"
GET_OUT_EDGES = "g.V([p, id]).outE().hasLabel(label).limit(n)"
GET_IN_EDGES = "g.V([p, id]).inE().hasLabel(label).limit(n)"


class CosmosTraversal:
    """Scoped, bounded traversal operations for retrieval."""

    def __init__(self, transport: Transport, target: str, version: str):
        graph = CosmosGremlinGraph(transport, target, version)
        self.transport, self.target, self.version = transport, target, version
        self.partition = graph.partition

    async def get(self, identifier):
        if not identifier.startswith(f"{self.partition}:"):
            raise ValueError("Vertex identity outside graph scope")
        rows = await self.transport.submit(GET_VERTEX, {"p": self.partition, "id": identifier})
        if len(rows) > 1:
            raise ValueError("Duplicate vertex identity")
        if not rows:
            return None
        node = _vertex(rows[0], self.partition)
        if node["id"] != identifier or node["target"] != self.target or node["version"] != self.version:
            raise ValueError("Vertex scope mismatch")
        return node

    async def edges(self, identifier, label, direction, limit):
        if not identifier.startswith(f"{self.partition}:") or direction not in {"in", "out"} or limit < 1:
            raise ValueError("Invalid traversal")
        if label not in {"HAS_TABLE", "HAS_COLUMN", "REFERENCES", "USES_COLUMN", "DEPENDS_ON"}:
            raise ValueError("Invalid edge label")
        query = GET_OUT_EDGES if direction == "out" else GET_IN_EDGES
        rows = await self.transport.submit(query, {"p": self.partition, "id": identifier, "label": label, "n": limit + 1})
        edges = [_edge(row) for row in rows]
        if len(edges) > limit + 1 or len({edge["id"] for edge in edges}) != len(edges):
            raise ValueError("Invalid traversal response")
        endpoint = "source" if direction == "out" else "target"
        if any(edge["label"] != label or edge[endpoint] != identifier or
               not edge["source"].startswith(f"{self.partition}:") or
               not edge["target"].startswith(f"{self.partition}:") for edge in edges):
            raise ValueError("Traversal scope or endpoint mismatch")
        return sorted(edges[:limit], key=lambda edge: edge["id"]), len(edges) > limit
