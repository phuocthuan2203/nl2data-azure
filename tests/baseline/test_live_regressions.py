import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

from app.application.public_evidence import public_span
from app.contracts.models import ExecutionProfile, RetrievalResult, RunContext, RunStatus
from app.engines.baseline.engine import BaselineEngine
from app.integrations.search.adapter import EvidenceSearchRetriever, SearchConfig
from app.knowledge.documents.projection import project
from app.observability.recorder import EvidenceRecorder


class Memory:
    def __init__(self):
        self.spans = {}

    async def save_span(self, span):
        self.spans[span.span_id] = span


class Retrieval:
    async def retrieve(self, request):
        return RetrievalResult(items=())


def test_invalid_decision_fails_with_safe_diagnostic_and_valid_clarification_waits():
    async def run(content):
        memory = Memory()
        profile = ExecutionProfile(name="test", version="1", model="fixture",
            max_clarification_turns=3, max_correction_attempts=0, sql_timeout_seconds=1,
            processing_timeout_seconds=2, knowledge_version="v1", data_version="v1", prompt_version="v1")
        context = RunContext(run_id=uuid4(), owner_id="owner", engine="baseline", target="financial",
                             original_question="ambiguous", profile=profile)
        class Model:
            async def invoke(self, request):
                return SimpleNamespace(content=json.dumps(content))
        engine = BaselineEngine(store=memory, model_factory=lambda _: Model(),
            retriever_factory=lambda _: Retrieval(), executor=None, schema_by_target={"financial": "schema"})
        result = await engine.start(context)
        span = next(s for s in memory.spans.values() if s.operation == "baseline")
        return result, public_span(span)
    bad, span = asyncio.run(run({"action": "answer", "sql": "SELECT 1", "message": "private-marker"}))
    assert bad.status == RunStatus.FAILED and bad.outcome_reason == "ValidationError"
    event = next(e for e in span.events if e.name == "decision_validation")
    assert event.payload == {"action": "answer", "error_types": ["value_error"],
                             "sql_present": True, "message_present": True}
    assert "private-marker" not in span.model_dump_json()
    good, _ = asyncio.run(run({"action": "clarify", "sql": None, "message": "Which year?"}))
    assert good.status == RunStatus.WAITING and good.response.message == "Which year?"


def test_public_retrieval_evidence_has_query_rank_score_provenance_and_version():
    async def run():
        memory = Memory()
        run_id = uuid4()
        recorder = EvidenceRecorder(memory, run_id)
        doc = project()[0]
        class Transport:
            async def search(self, body):
                assert body["search"] == "synthetic query"
                return {"value": [{**doc, "embedding_model": "text-embedding-3-small", "@search.score": 0.5}]}
        from app.contracts.models import RetrievalRequest
        req = RetrievalRequest(question="synthetic query", history=(), target="financial",
            knowledge_version="i1-financial-v1", needs=(), max_items=2, token_budget=10000)
        retriever = EvidenceSearchRetriever(Transport(), lambda _: None, recorder, lambda _: 1,
            SearchConfig(dimensions=3), mode="lexical", implementation_version="source-hash")
        result = await retriever.retrieve(req)
        span = public_span(next(s for s in memory.spans.values() if s.operation == "retrieval"))
        payload = span.events[0].payload
        assert payload["queries"] == ["synthetic query"]
        assert payload["items"] == [{"knowledge_id": result.items[0].knowledge_id, "rank": 1,
                                    "score": 0.5, "provenance": doc["provenance"]}]
        assert span.attributes["implementation_version"] == "source-hash"
    asyncio.run(run())
