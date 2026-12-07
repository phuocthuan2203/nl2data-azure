"""Bounded graph access protocol and deterministic in-memory implementation."""

from typing import Protocol


class GraphStore(Protocol):
    target: str
    version: str

    async def get(self, identifier: str) -> dict | None: ...
    async def edges(self, identifier: str, label: str, direction: str, limit: int) -> tuple[list[dict], bool]: ...


class MemoryGraph:
    def __init__(self, graph):
        self.target, self.version = graph["target"], graph["version"]
        self.vertices = {v["id"]: v for v in graph["vertices"]}
        if len(self.vertices) != len(graph["vertices"]):
            raise ValueError("Duplicate vertex identity")
        self.all_edges = sorted(graph["edges"], key=lambda edge: edge["id"])
        if len({e["id"] for e in self.all_edges}) != len(self.all_edges):
            raise ValueError("Duplicate edge identity")

    async def get(self, identifier):
        return self.vertices.get(identifier)

    async def edges(self, identifier, label, direction, limit):
        if direction not in {"out", "in"} or limit < 1:
            raise ValueError("Invalid traversal")
        endpoint = "source" if direction == "out" else "target"
        matches = [e for e in self.all_edges if e["label"] == label and e[endpoint] == identifier]
        return matches[:limit], len(matches) > limit
