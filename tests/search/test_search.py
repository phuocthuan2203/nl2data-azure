import asyncio
import json
from uuid import uuid4

import pytest

from app.contracts.models import EmbeddingResponse, Interaction, RetrievalRequest, Usage
from app.integrations.search.adapter import AzureSearchRetriever, SearchConfig, build_request
from app.integrations.search.index import (
    index_schema,
    upload_payload,
    verify_readback,
    verify_upload,
)
from app.knowledge.documents.projection import project


def request(**kwargs):
    return RetrievalRequest(
        question="original question",
        history=(Interaction(clarification="Which?", reply="This"),),
        target="financial",
        knowledge_version="i1-financial-v1",
        needs=(),
        max_items=10,
        token_budget=4000,
        **kwargs,
    )


class Embedder:
    async def embed(self, value):
        self.request = value
        return EmbeddingResponse(
            vectors=((0.1, 0.2, 0.3),),
            usage=Usage(
                invocation_id=uuid4(),
                run_id=value.run_id,
                span_id=uuid4(),
                model="m",
                deployment="d",
                status="ok",
            ),
        )


class Transport:
    def __init__(self, rows):
        self.rows = rows

    async def search(self, body):
        self.body = body
        return {"value": self.rows}


def test_schema_and_all_request_modes():
    schema = index_schema("knowledge", 3)
    fields = {field["name"]: field for field in schema["fields"]}
    assert fields["id"]["key"] and fields["embedding"]["dimensions"] == 3
    assert fields["target"]["filterable"] and fields["knowledge_version"]["filterable"]
    assert schema["vectorSearch"]["algorithms"][0]["hnswParameters"]["metric"] == "cosine"
    config = SearchConfig(dimensions=3)
    lexical = build_request(request(), "lexical", config)
    vector = build_request(request(), "vector", config, [1, 2, 3])
    hybrid = build_request(request(), "hybrid", config, [1, 2, 3])
    assert "vectorQueries" not in lexical and "search" not in vector
    assert hybrid["search"] == "original question\nClarification: Which?\nReply: This"
    assert hybrid["vectorQueries"][0]["k"] == 50 and hybrid["top"] == 10
    assert (
        "target eq 'financial'" in hybrid["filter"]
        and "knowledge_version eq 'i1-financial-v1'" in hybrid["filter"]
    )
    assert "queryType" not in hybrid
    with pytest.raises(ValueError):
        build_request(request(), "hybrid", config, [float("nan"), 1, 2])


def test_retrieval_preserves_selected_content_provenance_and_rank():
    doc = next(doc for doc in project() if doc["dependency_ids"])
    row = {**doc, "embedding_model": "text-embedding-3-small", "@search.score": 0.75}
    transport, embedder, run_id = Transport([row]), Embedder(), uuid4()
    retriever = AzureSearchRetriever(transport, embedder, run_id, lambda text: len(text) // 4, SearchConfig(dimensions=3))
    result = asyncio.run(retriever.retrieve(request()))
    item = result.items[0]
    assert item.content == doc["content"] and item.provenance == doc["provenance"]
    assert item.rank == 1 and item.score == 0.75
    assert item.relationships[0].target_id in doc["dependency_ids"]
    assert embedder.request.run_id == run_id and embedder.request.texts == (result.queries[0],)
    assert "search" in transport.body and "vectorQueries" in transport.body
    assert json.loads(item.content)["dependencies"]


def test_retrieval_fails_closed_and_enforces_budget():
    row = {**project()[0], "embedding_model": "text-embedding-3-small"}
    config = SearchConfig(dimensions=3)

    async def run(rows, counter=len):
        return await AzureSearchRetriever(
            Transport(rows), Embedder(), uuid4(), counter, config
        ).retrieve(request())

    with pytest.raises(ValueError, match="mismatched"):
        asyncio.run(run([{**row, "target": "wrong"}]))
    with pytest.raises(ValueError, match="duplicate"):
        asyncio.run(run([row, row], lambda _: 1))
    with pytest.raises(ValueError, match="Malformed"):
        asyncio.run(run([{**row, "dependency_ids": None}]))
    result = asyncio.run(run([row], lambda text: 1 if text == "[]" else 4001))
    assert not result.items and result.limits_reached == ("token_budget", f"token_budget:{row['id']}")


def test_upload_and_readback_verification():
    documents = project()
    vectors = {doc["id"]: [0.1, 0.2, 0.3] for doc in documents}
    payload = upload_payload(documents, vectors, 3)
    assert len(payload["value"]) == 79 and payload["value"][0]["@search.action"] == "upload"
    verify_upload(
        {"value": [{"key": doc["id"], "status": True} for doc in documents]}, set(vectors)
    )
    verify_readback(
        documents, [{**doc, "embedding_model": "text-embedding-3-small"} for doc in documents]
    )
    with pytest.raises(ValueError):
        verify_readback(documents, documents[:-1])
    with pytest.raises(ValueError):
        verify_upload({"value": []}, set(vectors))
    with pytest.raises(ValueError):
        upload_payload(documents, {}, 3)


def test_rest_transport_posts_and_sanitizes_failures(monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError

    from app.integrations.search.transport import AzureRestTransport, SearchTransportError

    captured = {}

    def open_response(req, timeout):
        captured.update(url=req.full_url, body=json.loads(req.data), timeout=timeout)
        return BytesIO(b'{"value": []}')

    monkeypatch.setattr("app.integrations.search.transport.urlopen", open_response)
    transport = AzureRestTransport(
        "https://example.search.windows.net", "knowledge", lambda: "fixture"
    )
    assert asyncio.run(transport.search({"search": "test"})) == {"value": []}
    assert captured["body"] == {"search": "test"} and "api-version=2025-09-01" in captured["url"]

    def fail(req, timeout):
        raise HTTPError(req.full_url, 403, "private response", {}, None)

    monkeypatch.setattr("app.integrations.search.transport.urlopen", fail)
    with pytest.raises(SearchTransportError, match="HTTP 403"):
        asyncio.run(transport.search({}))
    with pytest.raises(ValueError):
        AzureRestTransport("http://example.com", "knowledge", lambda: "fixture")


def test_document_embedding_uses_shared_contract_and_preserves_usage():
    from app.integrations.search.index import embed_documents

    docs = project()[:1]
    embedder, run_id = Embedder(), uuid4()
    vectors, usage = asyncio.run(embed_documents(docs, embedder, run_id, dimensions=3))
    assert vectors == {docs[0]["id"]: [0.1, 0.2, 0.3]}
    assert embedder.request.texts == (docs[0]["content"],) and usage.run_id == run_id


def test_oversized_first_result_does_not_hide_later_ranked_candidate():
    docs = {doc['id']: doc for doc in project()}
    rows = [{**docs[key], 'embedding_model': 'text-embedding-3-small'} for key in ('K105', 'K011')]
    from app.knowledge.context import default_count_tokens
    retriever = AzureSearchRetriever(Transport(rows), Embedder(), uuid4(), default_count_tokens,
                                     SearchConfig(dimensions=3))
    result = asyncio.run(retriever.retrieve(request()))
    assert [item.knowledge_id for item in result.items] == ['K011']
    assert result.items[0].rank == 2
    assert 'token_budget' in result.limits_reached


def test_repeated_prerequisite_is_referenced_without_losing_definition():
    from app.knowledge.context import default_count_tokens, knowledge_tokens
    docs = {doc['id']: doc for doc in project()}
    rows = [{**docs[key], 'embedding_model': 'text-embedding-3-small'} for key in ('K015', 'K023')]
    retriever = AzureSearchRetriever(Transport(rows), Embedder(), uuid4(), default_count_tokens,
                                     SearchConfig(dimensions=3))
    result = asyncio.run(retriever.retrieve(request()))
    assert [item.knowledge_id for item in result.items] == ['K015', 'K023']
    first, second = [json.loads(item.content) for item in result.items]
    complete = next(dep for dep in first['dependencies'] if dep['knowledge_id'] == 'K044')
    reference = next(dep for dep in second['dependencies'] if dep['knowledge_id'] == 'K044')
    assert complete['statement'] and complete['physical_grounding'] and 'scope' in complete
    assert reference['reference'] == 'previously_included_prerequisite'
    assert reference['role'] == complete['role']
    full_second = result.items[1].model_copy(update={'content': docs['K023']['content']})
    assert knowledge_tokens(result.items, default_count_tokens) < knowledge_tokens((result.items[0], full_second), default_count_tokens)


def test_prerequisite_compaction_requires_identical_earlier_selected_content():
    from app.knowledge.context import default_count_tokens
    from app.integrations.search.adapter import compact_repeated_prerequisites
    from app.contracts.models import KnowledgeItem
    docs = {doc['id']: doc for doc in project()}
    def item(key):
        return KnowledgeItem(knowledge_id=key, content=docs[key]['content'], rank=1, provenance='fixture')
    first, second = item('K015'), item('K023')
    altered = json.loads(first.content)
    altered['dependencies'][0]['statement'] += ' changed'
    conflicting = first.model_copy(update={'content': json.dumps(altered)})
    assert compact_repeated_prerequisites(second, [conflicting]).content == second.content
    assert compact_repeated_prerequisites(second, []).content == second.content
    reversed_result = compact_repeated_prerequisites(first, [second])
    reference = json.loads(reversed_result.content)['dependencies'][0]
    assert reference['reference'] == 'previously_included_prerequisite'
    rows = [{**docs[key], 'embedding_model': 'text-embedding-3-small'} for key in ('K105', 'K023')]
    result = asyncio.run(AzureSearchRetriever(Transport(rows), Embedder(), uuid4(), default_count_tokens,
                                               SearchConfig(dimensions=3)).retrieve(request()))
    assert [x.knowledge_id for x in result.items] == ['K023']
    assert 'statement' in json.loads(result.items[0].content)['dependencies'][0]
    assert 'token_budget:K105' in result.limits_reached
