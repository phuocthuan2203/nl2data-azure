import asyncio
import json
from queue import Queue

import pytest

from app.integrations.gremlin.client import create_client
from app.integrations.gremlin.adapter import DriverTransport


def test_client_uses_scoped_cosmos_graphson_v2(monkeypatch):
    pytest.importorskip("gremlin_python")
    from gremlin_python.driver import client, serializer

    captured = {}

    def fake_client(*args, **kwargs):
        captured.update(args=args, kwargs=kwargs)
        return captured

    monkeypatch.setattr(client, "Client", fake_client)
    for name, value in {
        "COSMOS_GREMLIN_ACCOUNT": "azure-experiment-gremlin",
        "COSMOS_GREMLIN_DATABASE": "nl2data",
        "COSMOS_GREMLIN_GRAPH": "nl2data-financial",
        "COSMOS_GREMLIN_KEY": "synthetic-key",
    }.items():
        monkeypatch.setenv(name, value)
    create_client()
    assert captured["args"] == ("wss://azure-experiment-gremlin.gremlin.cosmos.azure.com:443/", "g")
    assert captured["kwargs"]["username"] == "/dbs/nl2data/colls/nl2data-financial"
    assert captured["kwargs"]["password"] == "synthetic-key"
    assert isinstance(captured["kwargs"]["message_serializer"], serializer.GraphSONSerializersV2d0)
    monkeypatch.setenv("COSMOS_GREMLIN_GRAPH", "knowledge")
    with pytest.raises(ValueError, match="dedicated"):
        create_client()


def test_driver_transport_graphson_v2_bindings_and_paged_readback():
    pytest.importorskip("gremlin_python")
    from gremlin_python.driver.client import Client
    from gremlin_python.driver.serializer import GraphSONSerializersV2d0

    requests = []

    class Wire:
        def __init__(self):
            self.responses = Queue()

        def connect(self, url, headers):
            assert url == "ws://synthetic.invalid/gremlin"

        def write(self, message):
            length = message[0]
            assert message[1:1 + length] == b"application/vnd.gremlin-v2.0+json"
            request = json.loads(message[1 + length:])
            requests.append(request)
            request_id = request["requestId"]["@value"]
            for code, data in ((206, [{"id": "first"}]), (200, [{"id": "second"}])):
                self.responses.put(json.dumps({
                    "requestId": request_id,
                    "status": {"code": code, "message": "", "attributes": {}},
                    "result": {"data": data, "meta": {}},
                }).encode())

        def read(self):
            return self.responses.get(timeout=5)

        def close(self):
            pass

    client = Client("ws://synthetic.invalid/gremlin", "g", pool_size=1,
                    transport_factory=Wire, message_serializer=GraphSONSerializersV2d0())
    try:
        result = asyncio.run(DriverTransport(client).submit("g.V().has('partition', p)",
                                                           {"p": "synthetic:'quoted'"}))
    finally:
        client.close()
    assert result == [{"id": "first"}, {"id": "second"}]
    assert len(requests) == 1
    assert requests[0]["op"] == "eval"
    assert requests[0]["args"]["gremlin"] == "g.V().has('partition', p)"
    assert requests[0]["args"]["bindings"] == {"p": "synthetic:'quoted'"}
