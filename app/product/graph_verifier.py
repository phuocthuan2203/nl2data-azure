"""Verify the research graph against the product retrieval contract without writing."""

import asyncio
import copy
import json

from app.contracts.models import KnowledgeItem, RetrievalRequest, RetrievalResult
from app.integrations.gremlin.adapter import CosmosGremlinGraph, DriverTransport
from app.integrations.gremlin.client import create_client
from app.knowledge.context import default_count_tokens
from app.knowledge.graph.projection import project
from app.knowledge.graph.retrieval import GraphRetriever
from app.knowledge.graph.store import MemoryGraph


AFFECTED = ("K060", "K072", "K073", "K077", "K097", "K101", "K102", "K103", "K105",
            "K106", "K107", "K108")


def normalized(graph):
    graph = copy.deepcopy(graph)
    for vertex in graph["vertices"]:
        if vertex["label"] == "KnowledgeUnit":
            content = vertex["properties"]["content"]
            content["dependencies"] = [
                {key: item[key] for key in ("knowledge_id", "role")}
                for item in content["dependencies"]
            ]
    for kind in ("vertices", "edges"):
        graph[kind].sort(key=lambda item: item["id"])
    return graph


class SyntheticSearch:
    def __init__(self, key):
        self.key = key

    async def retrieve(self, request):
        return RetrievalResult(
            items=(KnowledgeItem(knowledge_id=self.key, content="fixture", rank=1,
                                 provenance="fixture"),),
            queries=(request.question,),
        )


async def verify():
    client = create_client()
    try:
        adapter = CosmosGremlinGraph(DriverTransport(client), "financial", "i1-financial-v1")
        actual = await adapter.read()
        await adapter.assert_dedicated(actual)
        expected = project()
        expected_by_id = {item["id"]: item for item in expected["vertices"]}
        actual_by_id = {item["id"]: item for item in actual["vertices"]}
        changed = sorted(key.rsplit(":", 1)[-1] for key in expected_by_id.keys() & actual_by_id.keys()
                         if expected_by_id[key] != actual_by_id[key])
        if normalized(expected) != normalized(actual):
            raise ValueError("Graph differs in retrieval-relevant content or relationships")
        probes = 0
        for key in AFFECTED:
            for budget in (4000, 12000):
                request = RetrievalRequest(
                    question="Explain account transactions and customer relationships", needs=(),
                    history=(), target="financial", knowledge_version="i1-financial-v1",
                    max_items=12, token_budget=budget,
                )
                left = await GraphRetriever(SyntheticSearch(key), MemoryGraph(expected),
                                            default_count_tokens).retrieve_detailed(request)
                right = await GraphRetriever(SyntheticSearch(key), MemoryGraph(actual),
                                             default_count_tokens).retrieve_detailed(request)
                if left != right:
                    raise ValueError(f"Synthetic retrieval differs for {key}")
                probes += 1
        print(json.dumps({"retrieval_contract_equal": True, "vertices": len(actual["vertices"]),
                          "edges": len(actual["edges"]), "raw_changed_knowledge": changed,
                          "synthetic_probes_matched": probes}, sort_keys=True))
    finally:
        await asyncio.to_thread(client.close)


if __name__ == "__main__":
    asyncio.run(verify())
