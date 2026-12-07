"""Project, ingest or verify with an explicitly supplied Gremlin client factory."""

import argparse
import asyncio
import importlib
import json

from app.integrations.gremlin.adapter import CosmosGremlinGraph, DriverTransport, compare
from app.knowledge.graph.projection import project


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
        if mode == "ingest":
            result = await adapter.ingest(graph)
        else:
            result = await adapter.read()
            compare(graph, result)
            result = {"vertices": len(result["vertices"]), "edges": len(result["edges"])}
        print(json.dumps(result, sort_keys=True))
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("project", "ingest", "verify"))
    parser.add_argument("--client-factory", help="caller-owned module:function returning a connected client")
    args = parser.parse_args()
    if args.mode != "project" and not args.client_factory:
        parser.error("--client-factory is required for ingest and verify")
    asyncio.run(run(args.mode, args.client_factory))


if __name__ == "__main__":
    main()
