import asyncio
from types import SimpleNamespace

import pytest

tiktoken = pytest.importorskip("tiktoken")

from app.integrations.search.index import index_schema  # noqa: E402
from app.integrations.search.live import (  # noqa: E402
    BudgetedEmbeddings, estimate_tokens, missing_documents, pacing_delay,
    read_state, retry_delay, schema_matches, write_state,
)
from app.knowledge.documents.projection import project  # noqa: E402


def test_schema_and_resume_reject_foreign_documents():
    schema = index_schema("nl2data-financial-v1")
    assert schema_matches(schema)
    schema["fields"][-1]["dimensions"] = 42
    assert not schema_matches(schema)
    docs = project()
    rows = [{**docs[0], "embedding_model": "text-embedding-3-small"}]
    assert len(missing_documents(docs, rows)) == 78
    rows[0]["content"] = "different"
    with pytest.raises(ValueError):
        missing_documents(docs, rows)
    with pytest.raises(ValueError):
        missing_documents(docs, [{"id": "foreign"}])


def test_pacing_and_retry_headers():
    assert pacing_delay([{"time": 100, "tokens": 600}], 500, 105,
                        {"tokens": 950, "period": 60, "interval": 10.5}) == 56
    assert retry_delay({"retry-after-ms": "1500"}) == 1.5
    assert retry_delay({"retry-after": "3"}) == 3
    assert retry_delay({"retry-after": "invalid"}) == 0


def test_token_estimate_preserves_complete_document():
    encoding = tiktoken.encoding_for_model("text-embedding-3-small")
    doc = next(d for d in project() if d["id"] == "K105")
    assert len(encoding.encode(doc["content"])) == 5863
    assert estimate_tokens(doc["content"], encoding) == 7071


def test_budget_records_attempt_before_request_and_persists_failure(tmp_path):
    path = tmp_path / "ledger.json"
    state = read_state(path)
    class Failure:
        async def create(self, **kwargs):
            assert len(read_state(path)["attempts"]) == 1
            exc = RuntimeError("rate limit")
            exc.status_code = 429
            exc.response = SimpleNamespace(headers={"retry-after-ms": "2500"})
            raise exc
    async def run():
        wrapper = BudgetedEmbeddings(Failure(), state, path,
                                     tiktoken.encoding_for_model("text-embedding-3-small"),
                                     {"tokens": 950, "period": 60, "interval": 10.5})
        with pytest.raises(RuntimeError):
            await wrapper.create(input=["test"])
        assert wrapper.last_delay == 2.5
        assert read_state(path)["attempts"][0]["status"] == 429
        state["attempts"] *= 121
        write_state(path, state)
        with pytest.raises(RuntimeError, match="budget"):
            await wrapper.create(input=["test"])
    asyncio.run(run())


def test_persisted_retry_after_is_respected(tmp_path, monkeypatch):
    path = tmp_path / "ledger.json"
    state = read_state(path)
    state["not_before"] = 110
    waits = []
    monkeypatch.setattr("app.integrations.search.live.time.time", lambda: 100)
    async def sleep(delay):
        waits.append(delay)
    monkeypatch.setattr("app.integrations.search.live.asyncio.sleep", sleep)
    class Success:
        async def create(self, **kwargs):
            return "ok"
    async def run():
        wrapper = BudgetedEmbeddings(Success(), state, path,
                                     tiktoken.encoding_for_model("text-embedding-3-small"),
                                     {"tokens": 950, "period": 60, "interval": 10.5})
        assert await wrapper.create(input=["test"]) == "ok"
    asyncio.run(run())
    assert waits == [10]


def test_ledger_is_bound_to_index(tmp_path, monkeypatch):
    import app.integrations.search.live as live

    path = tmp_path / 'state.json'
    write_state(path, {'version': 1, 'attempts': [], 'index': 'previous-index'})
    monkeypatch.setattr(live, 'INDEX', 'new-index')
    with pytest.raises(ValueError, match='another index'):
        read_state(path)
    write_state(path, {'version': 1, 'attempts': [], 'index': 'new-index'})
    assert read_state(path)['index'] == 'new-index'
