import asyncio
import time

import pytest

from app.application.deadline import run_deadline
from app.contracts.models import KnowledgeItem, RetrievalRequest, RetrievalResult
from app.knowledge.graph import retrieval
from app.knowledge.graph.retrieval import GraphRetriever
from app.knowledge.graph.store import MemoryGraph


def request():
    return RetrievalRequest(question="synthetic question", needs=("alpha", "beta", "gamma", "delta"),
                            history=(), target="fixture", knowledge_version="v1", max_items=20,
                            token_budget=4000)


def graph():
    vertices = []
    for key in ("A", "B"):
        vertices.append({"id": f"fixture:v1:KnowledgeUnit:{key}", "label": "KnowledgeUnit",
                         "target": "fixture", "version": "v1", "properties": {
                             "knowledge_id": key, "content": {"statement": "alpha beta gamma delta",
                             "dependencies": []}, "provenance": {"canonical_release": "fixture",
                             "canonical_file": "fixture", "knowledge_id": key}}})
    return MemoryGraph({"target": "fixture", "version": "v1", "vertices": vertices, "edges": []})


class DelayedSearch:
    def __init__(self, delay=0.025, fail=None):
        self.delay, self.fail = delay, fail
        self.active = self.peak = 0
        self.started, self.finished = [], []
        self.deadlines = []

    async def retrieve(self, query):
        self.active += 1
        self.peak = max(self.peak, self.active)
        self.started.append(query.question)
        self.deadlines.append(run_deadline.get())
        try:
            await asyncio.sleep(self.delay * (2 if "Knowledge need" in query.question else 1))
            if query.question == self.fail:
                raise RuntimeError("synthetic failure")
            ids = ("A", "B") if "Knowledge need" in query.question else ("B", "A")
            return RetrievalResult(items=tuple(KnowledgeItem(knowledge_id=key, content="seed", rank=i,
                                   provenance="fixture") for i, key in enumerate(ids, 1)),
                                   queries=(query.question,))
        finally:
            self.active -= 1
            self.finished.append(query.question)


def test_parallel_preserves_results_and_reduces_wall_time(monkeypatch):
    async def run():
        baseline = DelayedSearch()
        monkeypatch.setattr(retrieval, "SEARCH_CONCURRENCY", 1)
        start = time.monotonic()
        sequential = await GraphRetriever(baseline, graph(), len).retrieve_detailed(request())
        sequential_seconds = time.monotonic() - start
        parallel = DelayedSearch()
        monkeypatch.setattr(retrieval, "SEARCH_CONCURRENCY", 4)
        deadline = asyncio.get_running_loop().time() + 10
        token = run_deadline.set(deadline)
        try:
            start = time.monotonic()
            concurrent = await GraphRetriever(parallel, graph(), len).retrieve_detailed(request())
            parallel_seconds = time.monotonic() - start
        finally:
            run_deadline.reset(token)
        assert concurrent == sequential
        assert parallel.started == baseline.started and len(parallel.started) == 8
        assert parallel.finished != parallel.started
        assert parallel.peak == 4 and baseline.peak == 1 and parallel.active == 0
        assert all(value == deadline for value in parallel.deadlines)
        assert parallel_seconds < sequential_seconds * 0.6
        print(f"synthetic sequential={sequential_seconds:.3f}s concurrent={parallel_seconds:.3f}s")
    asyncio.run(run())


def test_failure_cancels_siblings_and_does_not_return_partial_results():
    async def run():
        search = DelayedSearch(fail="alpha")
        with pytest.raises(RuntimeError, match="synthetic failure"):
            await GraphRetriever(search, graph(), len).retrieve(request())
        assert search.active == 0 and len(search.started) == 4
    asyncio.run(run())


def test_shared_limit_applies_across_runs():
    async def run():
        search = DelayedSearch(delay=0.005)
        slots = asyncio.Semaphore(4)
        first = GraphRetriever(search, graph(), len, search_slots=slots)
        second = GraphRetriever(search, graph(), len, search_slots=slots)
        await asyncio.gather(first.retrieve(request()), second.retrieve(request()))
        assert search.peak == 4 and len(search.started) == 16 and search.active == 0
    asyncio.run(run())


@pytest.mark.parametrize("mode", ["deadline", "cancel"])
def test_cancellation_cleans_up_all_children(mode):
    async def run():
        search = DelayedSearch(delay=1)
        task = asyncio.create_task(GraphRetriever(search, graph(), len).retrieve(request()))
        await asyncio.sleep(0.02)
        if mode == "deadline":
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.02):
                    await task
        else:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert search.active == 0 and len(search.finished) == len(search.started) == 4
    asyncio.run(run())


def test_graph_diagnostics_remain_available_on_failure():
    from uuid import uuid4

    from app.application.public_evidence import public_span
    from app.knowledge.graph.retrieval import EvidenceGraphRetriever
    from app.observability.recorder import EvidenceRecorder

    class Persistence:
        def __init__(self):
            self.spans = []

        async def save_span(self, span):
            self.spans.append(span)

    async def run():
        persistence = Persistence()
        search = DelayedSearch(delay=0, fail="alpha")
        retriever = EvidenceGraphRetriever(GraphRetriever(search, graph(), len),
                                           EvidenceRecorder(persistence, uuid4()))
        with pytest.raises(RuntimeError):
            await retriever.retrieve(request())
        span = public_span(persistence.spans[-1])
        event = next(event for event in span.events if event.name == "graph_transport")
        assert event.payload == {"calls": 0, "failures": 0, "seconds": 0.0}
    asyncio.run(run())
