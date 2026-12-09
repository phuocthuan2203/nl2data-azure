import asyncio
import threading
from uuid import uuid4

import pytest

from app.integrations.search.transport import AzureRestTransport, SearchTransportError
from app.integrations.search.adapter import _EvidenceTransport
from app.observability.recorder import EvidenceRecorder


def test_cancelled_blocking_search_keeps_provider_slots_until_threads_finish():
    async def run():
        release = threading.Event()
        lock = threading.Lock()
        active = 0
        peak = 0
        transport = AzureRestTransport("https://example.com", "index", lambda: "fixture")

        def blocked(_body, _timeout):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            try:
                assert release.wait(2)
                return {"value": []}
            finally:
                with lock:
                    active -= 1

        transport._search = blocked
        first = [asyncio.create_task(transport.search({})) for _ in range(4)]
        try:
            for _ in range(100):
                if active == 4:
                    break
                await asyncio.sleep(0.01)
            assert active == 4
            for task in first:
                task.cancel()
            await asyncio.gather(*first, return_exceptions=True)
            next_task = asyncio.create_task(transport.search({}))
            await asyncio.sleep(0.03)
            assert active == 4 and not next_task.done()
            release.set()
            for _ in range(100):
                if next_task.done():
                    break
                await asyncio.sleep(0.01)
            assert next_task.done()
            assert await next_task == {"value": []}
            assert peak == 4
        finally:
            release.set()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(run())
    finally:
        loop.close()


def test_search_transport_records_sanitized_failure_span():
    class Persistence:
        def __init__(self):
            self.spans = []

        async def save_span(self, span):
            self.spans.append(span)

    class Failing:
        async def search(self, body):
            raise RuntimeError("private provider details")

    async def run():
        persistence = Persistence()
        wrapper = _EvidenceTransport(Failing(), EvidenceRecorder(persistence, uuid4()), uuid4())
        with pytest.raises(RuntimeError):
            await wrapper.search({})
        span = persistence.spans[-1]
        assert span.operation == "search.transport" and span.status == "error"
        assert span.error.code == "operation_failed" and "private" not in span.model_dump_json()
    asyncio.run(run())


def test_transient_retry_and_sanitized_public_attempts():
    from app.application.public_evidence import public_span

    class Persistence:
        async def save_span(self, span):
            self.span = span

    class Flaky:
        def __init__(self):
            self.calls = 0

        async def search(self, body):
            self.calls += 1
            if self.calls == 1:
                raise SearchTransportError("private detail", category="connection", retryable=True)
            return {"value": [body]}

    async def run():
        store, transport = Persistence(), Flaky()
        result = await _EvidenceTransport(transport, EvidenceRecorder(store, uuid4()), uuid4()).search({"q": "fixture"})
        assert result == {"value": [{"q": "fixture"}]} and transport.calls == 2
        span = public_span(store.span)
        assert [event.payload for event in span.events] == [
            {"attempt": 1, "status": "error", "category": "connection"},
            {"attempt": 2, "status": "success"},
        ]
        assert "private detail" not in span.model_dump_json()
    asyncio.run(run())


@pytest.mark.parametrize("status,retryable,category", [
    (400, False, "request_error"), (401, False, "authentication"),
    (403, False, "authentication"), (408, True, "timeout"),
    (429, True, "rate_limit"), (503, True, "provider_unavailable"),
])
def test_http_failure_classification(monkeypatch, status, retryable, category):
    from urllib.error import HTTPError

    def fail(request, timeout):
        raise HTTPError(request.full_url, status, "private", {}, None)

    monkeypatch.setattr("app.integrations.search.transport.urlopen", fail)
    transport = AzureRestTransport("https://example.com", "index", lambda: "fixture")
    with pytest.raises(SearchTransportError) as error:
        transport._search({}, 1)
    assert error.value.retryable is retryable and error.value.category == category
    assert "private" not in str(error.value)


def test_deadline_prevents_retry_and_nontransient_never_retries():
    from app.application.deadline import run_deadline

    class Persistence:
        async def save_span(self, span):
            self.span = span

    class Failing:
        def __init__(self, retryable):
            self.calls, self.retryable = 0, retryable

        async def search(self, body):
            self.calls += 1
            raise SearchTransportError("failure", category="timeout", retryable=self.retryable)

    async def run():
        for retryable in (True, False):
            store, transport = Persistence(), Failing(retryable)
            token = run_deadline.set(asyncio.get_running_loop().time() + .1)
            try:
                with pytest.raises(SearchTransportError):
                    await _EvidenceTransport(transport, EvidenceRecorder(store, uuid4()), uuid4()).search({})
            finally:
                run_deadline.reset(token)
            assert transport.calls == 1
            assert store.span.events[0].payload["category"] == "timeout"
    asyncio.run(run())


def test_retry_exhaustion_propagates_failure():
    class Persistence:
        async def save_span(self, span):
            self.span = span

    class Failing:
        calls = 0

        async def search(self, body):
            self.calls += 1
            raise SearchTransportError("failure", category="provider_unavailable", retryable=True)

    async def run():
        store, transport = Persistence(), Failing()
        with pytest.raises(SearchTransportError):
            await _EvidenceTransport(transport, EvidenceRecorder(store, uuid4()), uuid4()).search({})
        assert transport.calls == 2 and store.span.status == "error"
        assert [e.payload["attempt"] for e in store.span.events if e.name == "search_attempt"] == [1, 2]
    asyncio.run(run())
