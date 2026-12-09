import asyncio
import threading
from uuid import uuid4

import pytest

from app.integrations.search.transport import AzureRestTransport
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
