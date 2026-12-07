"""Project, ingest or verify with an explicitly supplied Gremlin client factory."""

import argparse
import asyncio
import importlib
import json

from app.integrations.gremlin.adapter import CosmosGremlinGraph, CosmosTraversal, DriverTransport, compare
from app.integrations.gremlin.search_smoke import azure_search, verify_search_graph
from app.knowledge.graph.projection import project


async def verify_traversal(traversal, graph):
    """Check a bounded prerequisite chain against the canonical projection."""
    prefix = f"{graph['target']}:{graph['version']}:KnowledgeUnit:"
    nodes = {node["id"]: node for node in graph["vertices"]}
    evidence = []
    for source, destination in (("K060", "K012"), ("K012", "K002")):
        source_id, destination_id = prefix + source, prefix + destination
        actual_node = await traversal.get(source_id)
        if actual_node != nodes[source_id]:
            raise ValueError(f"Traversal vertex mismatch: {source}")
        expected = sorted((edge for edge in graph["edges"] if edge["source"] == source_id
                           and edge["label"] == "DEPENDS_ON"), key=lambda edge: edge["id"])
        actual, truncated = await traversal.edges(source_id, "DEPENDS_ON", "out", 60)
        if truncated or actual != expected:
            raise ValueError(f"Traversal dependencies mismatch: {source}")
        matching = [edge for edge in actual if edge["target"] == destination_id]
        role = "supported semantic/schema prerequisite"
        if len(matching) != 1 or matching[0]["properties"].get("role") != role:
            raise ValueError(f"Expected prerequisite missing: {source} -> {destination}")
        evidence.append({"source": source, "target": destination, "role": role,
                         "outgoing_dependencies": len(actual)})
    if await traversal.get(prefix + "K002") != nodes[prefix + "K002"]:
        raise ValueError("Traversal vertex mismatch: K002")
    return {"target": graph["target"], "version": graph["version"], "dependencies": evidence}


async def run(mode, factory):
    graph = project()
    if mode == "project":
        print(json.dumps(graph, ensure_ascii=False, sort_keys=True))
        return
    module, separator, name = factory.partition(":")
    if not separator or not module or not name:
        raise ValueError("Client factory must be module:function")
    client = getattr(importlib.import_module(module), name)()
    try:
        adapter = CosmosGremlinGraph(DriverTransport(client), graph["target"], graph["version"])
        if mode in ("ingest", "live"):
            await adapter.assert_dedicated(await adapter.read())
            result = await adapter.ingest(graph)
            await adapter.assert_dedicated(await adapter.read())
            if mode == "live":
                traversal = CosmosTraversal(adapter.transport, graph["target"], graph["version"])
                dependency = await verify_traversal(traversal, graph)
                async with azure_search() as (search, count_tokens):
                    search_result = await verify_search_graph(search, traversal, count_tokens)
                result = {"counts_by_label": result, "dependency": dependency,
                          "search_graph": search_result, "embedding_inputs": 1}
        elif mode == "traversal":
            result = await verify_traversal(CosmosTraversal(adapter.transport, graph["target"],
                                                             graph["version"]), graph)
        elif mode == "search-smoke":
            async with azure_search() as (search, count_tokens):
                result = await verify_search_graph(
                    search, CosmosTraversal(adapter.transport, graph["target"], graph["version"]),
                    count_tokens,
                )
        else:
            result = await adapter.read()
            compare(graph, result)
            await adapter.assert_dedicated(result)
            result = {"vertices": len(result["vertices"]), "edges": len(result["edges"])}
        print(json.dumps(result, sort_keys=True))
    finally:
        await asyncio.to_thread(client.close)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("project", "ingest", "verify", "traversal", "search-smoke", "live"))
    parser.add_argument("--client-factory", help="caller-owned module:function returning a connected client")
    args = parser.parse_args()
    if args.mode != "project" and not args.client_factory:
        parser.error("--client-factory is required for live modes")
    asyncio.run(run(args.mode, args.client_factory))


if __name__ == "__main__":
    main()
