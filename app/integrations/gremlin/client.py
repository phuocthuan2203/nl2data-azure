"""Build a Cosmos Gremlin client from an owner-provided runtime credential."""

import os
import re


def create_client():
    """Create the pinned GraphSON v2 client for the dedicated project graph."""
    from gremlin_python.driver.client import Client
    from gremlin_python.driver.serializer import GraphSONSerializersV2d0

    account = os.environ["COSMOS_GREMLIN_ACCOUNT"]
    database = os.environ["COSMOS_GREMLIN_DATABASE"]
    graph = os.environ["COSMOS_GREMLIN_GRAPH"]
    if any(not re.fullmatch(r"[A-Za-z0-9_-]+", value) for value in (account, database, graph)):
        raise ValueError("Invalid Cosmos resource name")
    if (account, database, graph) != ("azure-experiment-gremlin", "nl2data", "nl2data-financial"):
        raise ValueError("Client must target the dedicated project graph")
    return Client(
        f"wss://{account}.gremlin.cosmos.azure.com:443/", "g",
        username=f"/dbs/{database}/colls/{graph}",
        password=os.environ["COSMOS_GREMLIN_KEY"],
        message_serializer=GraphSONSerializersV2d0(),
        read_timeout=30,
        write_timeout=30,
    )
