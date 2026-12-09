import runpy
import sys
from io import BytesIO
from urllib.error import HTTPError, URLError

from app.integrations.search import transport


def test_diagnostic_is_bounded_and_sanitized(monkeypatch, capsys):
    namespace = runpy.run_path("scripts/diagnose-search-transport.py")
    calls = []

    class Credential:
        def get_token(self, _scope):
            return type("Token", (), {"token": "secret-fixture"})()

        def close(self):
            pass

    class Response(BytesIO):
        status = 200

    def open_fixture(request, timeout):
        calls.append((request, timeout))
        if len(calls) == 1:
            raise HTTPError(request.full_url, 429, "private", {"Retry-After": "3"}, None)
        if len(calls) == 2:
            raise URLError(TimeoutError("private"))
        return Response(b'{"value": []}')

    monkeypatch.setattr(sys, "argv", ["diagnostic", "--owner-authorized"])
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://fixture.invalid")
    monkeypatch.setenv("AZURE_SEARCH_INDEX", "nl2data-financial-r2")
    monkeypatch.setattr(transport, "urlopen", open_fixture)
    namespace["main"].__globals__["AzureCliCredential"] = Credential
    assert namespace["main"]() == 0
    output = capsys.readouterr().out
    assert len(calls) == 6
    assert '"http_status": 429' in output and '"retry_after_seconds": 3' in output
    assert '"reason_class": "TimeoutError"' in output
    assert "secret-fixture" not in output and "private" not in output
    assert all(timeout == 30 for _, timeout in calls)


def test_diagnostic_requires_authorization(monkeypatch, capsys):
    namespace = runpy.run_path("scripts/diagnose-search-transport.py")
    monkeypatch.setattr(sys, "argv", ["diagnostic"])
    assert namespace["main"]() == 2
    assert "authorization required" in capsys.readouterr().out
