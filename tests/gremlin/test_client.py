import asyncio
import base64
import json
import sys
from queue import Queue
from types import SimpleNamespace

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
    assert captured["kwargs"]["read_timeout"] == 30
    assert captured["kwargs"]["write_timeout"] == 30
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


def test_real_websocket_transport_with_synthetic_authentication():
    pytest.importorskip("gremlin_python")
    web = pytest.importorskip("aiohttp.web")
    from gremlin_python.driver.client import Client
    from gremlin_python.driver.serializer import GraphSONSerializersV2d0

    async def check():
        observed = {}

        def unpack(message):
            data = message.data
            size = data[0]
            assert data[1:1 + size] == b"application/vnd.gremlin-v2.0+json"
            return json.loads(data[1 + size:])

        def response(request_id, code, data):
            return {"requestId": request_id,
                    "status": {"code": code, "message": "", "attributes": {}},
                    "result": {"data": data, "meta": {}}}

        async def handler(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            query = unpack(await ws.receive())
            request_id = query["requestId"]["@value"]
            observed["query"] = query["args"]
            await ws.send_json(response(request_id, 407, []))
            auth = unpack(await ws.receive())
            observed["authenticated"] = (
                auth["op"] == "authentication" and
                base64.b64decode(auth["args"]["sasl"]) == b"\x00synthetic-user\x00synthetic-key"
            )
            await ws.send_json(response(request_id, 200, [{"id": "synthetic"}]))
            await ws.close()
            return ws

        app = web.Application()
        app.router.add_get("/gremlin", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        client = Client(f"ws://127.0.0.1:{port}/gremlin", "g", pool_size=1,
                        username="synthetic-user", password="synthetic-key",
                        message_serializer=GraphSONSerializersV2d0())
        try:
            result = await DriverTransport(client).submit("g.V().has('partition', p)",
                                                          {"p": "synthetic"})
        finally:
            await asyncio.to_thread(client.close)
            await runner.cleanup()
        assert result == [{"id": "synthetic"}]
        assert observed["authenticated"]
        assert observed["query"]["bindings"] == {"p": "synthetic"}

    asyncio.run(check())


def test_tool_closes_client_outside_running_event_loop(monkeypatch):
    from app.integrations.gremlin import tool

    closed = []

    class Client:
        def close(self):
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            closed.append(True)

    async def fake_traversal(traversal, graph):
        return {"status": "ok"}

    monkeypatch.setitem(sys.modules, "synthetic_gremlin_factory", SimpleNamespace(create=Client))
    monkeypatch.setattr(tool, "verify_traversal", fake_traversal)
    asyncio.run(tool.run("traversal", "synthetic_gremlin_factory:create"))
    assert closed == [True]


def test_application_closes_graph_client_outside_event_loop(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    class AsyncResource:
        async def close(self):
            pass

        async def dispose(self):
            pass

    class SyncResource:
        def close(self):
            pass

    class Client:
        closed = False

        def submit(self, *args, **kwargs):
            raise AssertionError("No graph request expected")

        def close(self):
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            self.closed = True

    class Manager:
        def __init__(self, *args):
            pass

        async def open(self):
            pass

        async def close(self):
            pass

    client = Client()
    monkeypatch.setitem(sys.modules, "synthetic_app_factory", SimpleNamespace(create=lambda: client))
    for name, value in {
        "NL2DATA_APP_DATABASE_URL": "postgresql://synthetic",
        "NL2DATA_FINANCIAL_CONNINFO": "host=synthetic",
        "NL2DATA_SEARCH_MODE": "hybrid",
        "NL2DATA_GRAPH_MODE": "cosmos",
        "NL2DATA_GREMLIN_CLIENT_FACTORY": "synthetic_app_factory:create",
        "AZURE_OPENAI_ENDPOINT": "https://synthetic.invalid",
        "AZURE_SEARCH_ENDPOINT": "https://synthetic.invalid",
        "AZURE_SEARCH_INDEX": "synthetic",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(main, "create_async_engine", lambda *_, **kwargs: AsyncResource())
    monkeypatch.setattr(main, "Store", lambda *_: object())
    monkeypatch.setattr(main, "AzureCliCredential", AsyncResource)
    monkeypatch.setattr(main, "SyncAzureCliCredential", SyncResource)
    monkeypatch.setattr(main, "azure_client", lambda *_: AsyncResource())
    monkeypatch.setattr(main, "RunManager", Manager)
    monkeypatch.setattr(main, "api_router", lambda *_: __import__("fastapi").APIRouter())
    monkeypatch.setattr(main, "web_router", lambda *_, **__: __import__("fastapi").APIRouter())
    with TestClient(main.create_app()):
        assert not client.closed
    assert client.closed


def test_driver_read_timeout_with_stalled_local_server():
    from aiohttp import web
    from gremlin_python.driver.client import Client

    async def check():
        async def handler(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            await ws.receive()
            await asyncio.sleep(.3)
            await ws.close()
            return ws

        app = web.Application()
        app.router.add_get("/gremlin", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        client = Client(f"ws://127.0.0.1:{port}/gremlin", "g", pool_size=1,
                        read_timeout=.05, write_timeout=.05)
        try:
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(2):
                    await DriverTransport(client).submit("g.V()", {})
        finally:
            await asyncio.to_thread(client.close)
            await runner.cleanup()

    asyncio.run(check())
