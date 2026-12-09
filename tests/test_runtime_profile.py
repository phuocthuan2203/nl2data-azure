from types import SimpleNamespace

from app import main


def test_evaluation_deadline_is_shared_and_versioned(monkeypatch):
    captured = {}

    class Manager:
        def __init__(self, store, engines, profiles):
            captured.update(engines=engines, profiles=profiles)

    monkeypatch.setenv("NL2DATA_SEARCH_MODE", "hybrid")
    monkeypatch.setenv("NL2DATA_GRAPH_MODE", "fixture")
    monkeypatch.setenv("NL2DATA_APP_DATABASE_URL", "postgresql+psycopg://fixture@localhost/fixture")
    monkeypatch.setenv("NL2DATA_FINANCIAL_CONNINFO", "dbname=fixture")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.com")
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://example.com")
    monkeypatch.setenv("AZURE_SEARCH_INDEX", "fixture")
    def fake_engine(url, **kwargs):
        captured["database"] = kwargs
        return SimpleNamespace()

    monkeypatch.setattr(main, "create_async_engine", fake_engine)
    monkeypatch.setattr(main, "AzureCliCredential", lambda: SimpleNamespace())
    monkeypatch.setattr(main, "SyncAzureCliCredential", lambda: SimpleNamespace())
    monkeypatch.setattr(main, "azure_client", lambda *args: SimpleNamespace())
    monkeypatch.setattr(main, "RunManager", Manager)
    main.create_app()

    evaluation = captured["profiles"]["evaluation"]
    assert set(captured["engines"]) == {"baseline", "proposed"}
    assert evaluation.version == "2" and evaluation.processing_timeout_seconds == 120
    assert evaluation.runtime.model_timeout_seconds == 30
    assert evaluation.sql_timeout_seconds == 20
    assert captured["profiles"]["local-graph-fixture"].processing_timeout_seconds == 60
    assert captured["database"]["pool_timeout"] > 0
    assert captured["database"]["connect_args"]["connect_timeout"] > 0
    options = captured["database"]["connect_args"]["options"]
    assert "lock_timeout=" in options and "statement_timeout=" in options
