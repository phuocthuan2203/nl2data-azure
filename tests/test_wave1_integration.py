"""Cross-component evidence against a disposable application PostgreSQL database."""

import asyncio
import os
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import create_async_engine

from app.contracts.models import ExecutionProfile, RetrievalRequest, RunContext, RunRecord, RunStatus
from app.integrations.llm import AzureModels
from app.integrations.search.adapter import EvidenceSearchRetriever, SearchConfig
from app.knowledge.documents.projection import project
from app.observability.recorder import EvidencePersistenceError, EvidenceRecorder
from app.persistence.store import Store


@pytest.mark.skipif(not os.environ.get("WP01_TEST_DATABASE_URL"), reason="PostgreSQL test URL required")
def test_retrieval_embedding_and_durable_evidence():
    url = os.environ["WP01_TEST_DATABASE_URL"]
    assert url.rsplit("/", 1)[-1] == "wp01_test"
    config = Config()
    config.set_main_option("script_location", "migrations")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    async def run():
        engine = create_async_engine(url)
        store = Store(engine)
        run_id = uuid4()
        profile = ExecutionProfile(name="test", version="1", model="fixture",
            max_clarification_turns=3, max_correction_attempts=2, sql_timeout_seconds=2,
            processing_timeout_seconds=10, knowledge_version="i1-financial-v1",
            data_version="1", prompt_version="1")
        context = RunContext(run_id=run_id, owner_id="owner", engine="fixture",
            target="financial", original_question="question", profile=profile)
        await store.save_run(RunRecord(context=context, status=RunStatus.QUEUED,
                                      created_at=datetime.now(UTC)))
        recorder = EvidenceRecorder(store, run_id)

        async def embed(**kwargs):
            assert kwargs["input"] == ["question"]
            return SimpleNamespace(data=[SimpleNamespace(index=0, embedding=[0.1, 0.2, 0.3])],
                usage=SimpleNamespace(prompt_tokens=2, completion_tokens=None), _request_id="fixture")

        class Transport:
            async def search(self, body):
                assert "target eq 'financial'" in body["filter"]
                return {"value": [{**project()[0], "embedding_model": "text-embedding-3-small"}]}

        def models(parent_span_id):
            return AzureModels(SimpleNamespace(embeddings=SimpleNamespace(create=embed)),
                               recorder, dimensions=3, parent_span_id=parent_span_id)

        retriever = EvidenceSearchRetriever(Transport(), models, recorder, lambda _: 1,
                                            SearchConfig(dimensions=3))
        result = await retriever.retrieve(RetrievalRequest(question="question", history=(),
            target="financial", knowledge_version="i1-financial-v1", needs=(),
            max_items=2, token_budget=10))
        spans, usages = await store.get_evidence("owner", run_id)
        parent_record = next(s for s in spans if s.operation == "retrieval")
        child = next(s for s in spans if s.parent_span_id == parent_record.span_id)
        assert parent_record.events[0].payload["knowledge_ids"] == [result.items[0].knowledge_id]
        assert len(usages) == 1 and usages[0].span_id == child.span_id
        assert usages[0].run_id == run_id and usages[0].input_tokens == 2
        await asyncio.gather(store.save_usage(usages[0]), store.save_usage(usages[0]))
        assert len((await store.get_evidence("owner", run_id))[1]) == 1
        with pytest.raises(ValueError, match="identity"):
            await store.save_usage(usages[0].model_copy(update={"input_tokens": 99}))
        with pytest.raises(ValueError, match="another run"):
            await EvidenceRecorder(store, uuid4()).save_usage(usages[0])
        missing_run = uuid4()
        with pytest.raises(EvidencePersistenceError):
            await EvidenceRecorder(store, missing_run).save_span(parent_record.model_copy(
                update={"run_id": missing_run, "span_id": uuid4()}))
        await engine.dispose()

    try:
        asyncio.run(run())
    finally:
        command.downgrade(config, "base")
