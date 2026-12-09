import asyncio
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from pydantic import BaseModel

from app.contracts.models import EmbeddingRequest, ModelRequest
from app.integrations.llm import AzureModels, ModelCallError, PromptTemplate
from app.observability.recorder import EvidencePersistenceError, EvidenceRecorder


class Store:
    def __init__(self):
        self.spans, self.usages = {}, {}

    async def save_span(self, span):
        self.spans[span.span_id] = span

    async def save_usage(self, usage):
        assert usage.invocation_id not in self.usages
        self.usages[usage.invocation_id] = usage


class Reply:
    def __init__(self):
        self.choices = [NS(message=NS(content='{"answer":"ok"}', refusal=None), finish_reason="stop")]
        self.usage = NS(prompt_tokens=12, completion_tokens=3,
                        prompt_tokens_details=NS(cached_tokens=2))
        self._request_id = "request-1"
        self.data = [NS(index=0, embedding=[0.1, 0.2])]

    def model_dump(self, **kwargs):
        return {"choices": [{"content": "ok"}]}


def setup(responses, **kwargs):
    store, run = Store(), uuid4()

    async def call(**body):
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    client = NS(chat=NS(completions=NS(create=call)), embeddings=NS(create=call))
    adapter = AzureModels(client, EvidenceRecorder(store, run), dimensions=2, **kwargs)
    return store, run, adapter


def test_prompt_hash_tracks_template(tmp_path):
    path = tmp_path / "prompt.txt"
    path.write_text("Hello {name}")
    first = PromptTemplate.load("test", path)
    path.write_text("Hello {name}!")
    assert first.version != PromptTemplate.load("test", path).version
    assert first.text.format(name="world") == "Hello world"


def test_typed_response_retry_and_evidence():
    class RateLimit(Exception):
        status_code = 429

    class Answer(BaseModel):
        answer: str

    store, run, adapter = setup([RateLimit(), Reply()], capture_content=True)
    request = ModelRequest(run_id=run, prompt_id="p", prompt_version="hash", content="question")
    parsed, usage = asyncio.run(adapter.invoke_typed(request, Answer))
    assert parsed.answer == "ok"
    assert usage.input_tokens == 12 and usage.cached_tokens == 2 and usage.estimated_cost is None
    assert len(store.usages) == 2
    assert [u.status for u in store.usages.values()] == ["error", "success"]
    assert next(iter(store.usages.values())).input_tokens is None
    span = next(iter(store.spans.values()))
    assert span.status == "success" and span.run_id == run
    assert all(u.span_id == span.span_id for u in store.usages.values())
    assert [e.name for e in span.events] == ["request", "attempt", "request", "attempt", "response"]


def test_embedding_and_cross_run():
    store, run, adapter = setup([Reply()])
    result = asyncio.run(adapter.embed(EmbeddingRequest(run_id=run, texts=("x",), model_version="v")))
    assert result.vectors == ((0.1, 0.2),)
    assert len(store.usages) == 1
    with pytest.raises(ValueError):
        asyncio.run(adapter.embed(EmbeddingRequest(run_id=uuid4(), texts=("x",), model_version="v")))


def test_failure_recorded_without_exception_details():
    store, run, adapter = setup([ValueError("sensitive")])
    request = ModelRequest(run_id=run, prompt_id="p", prompt_version="v", content="secret")
    with pytest.raises(ModelCallError):
        asyncio.run(adapter.invoke(request))
    span = next(iter(store.spans.values()))
    assert span.status == "error" and "sensitive" not in span.model_dump_json()
    assert "secret" not in span.model_dump_json()


def test_persistence_failure_is_explicit():
    store, run, adapter = setup([Reply()])

    async def fail(record):
        raise OSError("private detail")

    store.save_usage = fail
    with pytest.raises(EvidencePersistenceError):
        asyncio.run(adapter.invoke(ModelRequest(run_id=run, prompt_id="p", prompt_version="v", content="x")))


def test_nested_spans():
    store, run, _ = setup([])
    recorder = EvidenceRecorder(store, run)

    async def record():
        async with recorder.span("outer") as parent:
            async with recorder.span("inner", parent_span_id=parent.span_id):
                pass
    asyncio.run(record())
    spans = list(store.spans.values())
    assert spans[1].parent_span_id == spans[0].span_id
    assert all(span.run_id == run and span.status == "success" for span in spans)


def test_typed_validation_failure_retains_usage():
    class Answer(BaseModel):
        answer: int

    store, run, adapter = setup([Reply()])
    request = ModelRequest(run_id=run, prompt_id="p", prompt_version="v", content="x")
    with pytest.raises(ModelCallError) as exc:
        asyncio.run(adapter.invoke_typed(request, Answer))
    assert exc.value.code == "invalid_response"
    assert next(iter(store.usages.values())).input_tokens == 12
    assert next(iter(store.spans.values())).status == "error"


def test_redaction_and_result_linkage():
    store, run, adapter = setup([Reply()], capture_content=True, result_id=uuid4())
    request = ModelRequest(run_id=run, prompt_id="p", prompt_version="v",
                           content="Bearer sensitive-value")
    asyncio.run(adapter.invoke(request))
    span = next(iter(store.spans.values()))
    assert "sensitive-value" not in span.model_dump_json()
    assert "[REDACTED]" in span.model_dump_json()
    assert "result_id" in span.attributes


def test_versioned_cost_and_unknown_cached_usage():
    from decimal import Decimal

    from app.integrations.llm import Pricing

    price = Pricing("rates-v1", Decimal("2"), Decimal("4"), Decimal("1"))
    store, run, adapter = setup([Reply()], pricing={"gpt-4.1-mini": price})
    response = asyncio.run(adapter.invoke(ModelRequest(run_id=run, prompt_id="p", prompt_version="v", content="x")))
    assert response.usage.estimated_cost == Decimal("0.000034")
    assert response.usage.pricing_version == "rates-v1"
    assert price.estimate(12, 3, None) is None


def test_embedding_batch_attempts_preserve_counts_and_unknown_usage():
    class RateLimit(Exception):
        status_code = 429

    reply = Reply()
    reply.data = [NS(index=0, embedding=[0.1, 0.2]), NS(index=1, embedding=[0.3, 0.4])]
    reply.usage = None
    store, run, adapter = setup([RateLimit(), reply])
    asyncio.run(adapter.embed(EmbeddingRequest(run_id=run, texts=("x", "y"), model_version="v")))
    attempts = list(store.usages.values())
    assert [(u.status, u.embedding_input_items) for u in attempts] == [("error", 2), ("success", 2)]
    assert all(u.input_tokens is None for u in attempts)


def test_historical_usage_has_unknown_embedding_input_items():
    store, run, adapter = setup([Reply()])
    result = asyncio.run(adapter.embed(EmbeddingRequest(run_id=run, texts=("x",), model_version="v")))
    data = result.usage.model_dump()
    del data["embedding_input_items"]
    assert type(result.usage).model_validate(data).embedding_input_items is None


def test_synthetic_embedding_pricing_and_missing_pricing():
    from decimal import Decimal
    from app.integrations.llm import Pricing

    rates = Pricing("synthetic-only-v1", Decimal("2"), Decimal("0"))
    store, run, adapter = setup([Reply()], pricing={"text-embedding-3-small": rates})
    response = asyncio.run(adapter.embed(EmbeddingRequest(run_id=run, texts=("x",), model_version="v")))
    assert response.usage.estimated_cost == Decimal("0.000024")
    assert response.usage.pricing_version == "synthetic-only-v1"
    store, run, adapter = setup([Reply()])
    response = asyncio.run(adapter.embed(EmbeddingRequest(run_id=run, texts=("x",), model_version="v")))
    assert response.usage.estimated_cost is None and response.usage.pricing_version is None


def test_cancelled_model_attempt_preserves_unknown_usage():
    from app.application.measurement import summarize_usage

    async def run():
        started = asyncio.Event()

        async def call(**body):
            started.set()
            await asyncio.Event().wait()

        store = Store()
        run_id = uuid4()
        client = NS(chat=NS(completions=NS(create=call)))
        adapter = AzureModels(client, EvidenceRecorder(store, run_id))
        request = ModelRequest(run_id=run_id, prompt_id="p", prompt_version="v", content="fixture")
        task = asyncio.create_task(adapter.invoke(request))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert len(store.usages) == 1
        usage = next(iter(store.usages.values()))
        assert usage.status == "unknown" and usage.input_tokens is None
        assert usage.output_tokens is None and usage.estimated_cost is None
        span = next(iter(store.spans.values()))
        assert span.status == "error" and usage.span_id == span.span_id
        summary = summarize_usage([span], [usage])
        assert summary.chat_attempts == 1 and summary.unknown_status_attempts == 1
        assert summary.input_tokens is None and summary.estimated_cost is None

    asyncio.run(run())


def test_product_usage_records_response_model_and_unknown_failed_attempt():
    class RateLimit(Exception):
        status_code = 429

    reply = Reply()
    reply.model = 'actual-model-version'
    store, run, adapter = setup([RateLimit(), reply], record_response_model=True,
                                chat_model='configured-model', chat_deployment='deployment-name')
    request = ModelRequest(run_id=run, prompt_id='p', prompt_version='v', content='fixture')
    response = asyncio.run(adapter.invoke(request))
    attempts = list(store.usages.values())
    assert attempts[0].model == 'unknown' and attempts[0].input_tokens is None
    assert response.usage.model == 'actual-model-version'
    assert response.usage.deployment == 'deployment-name'
    assert response.usage.input_tokens == 12 and response.usage.cached_tokens == 2
