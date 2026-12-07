import pytest

from app.integrations.gremlin.client import create_client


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
