"""Azure AI Search request construction and shared retrieval adapter."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.contracts.models import (
    EmbeddingRequest,
    KnowledgeItem,
    Relationship,
    RetrievalRequest,
    RetrievalResult,
)
from app.contracts.ports import Embedder

DIMENSIONS = 1536
MODEL = "text-embedding-3-small"
API_VERSION = "2025-09-01"


class SearchTransport(Protocol):
    async def search(self, body: dict) -> dict: ...


def validate_vector(vector, dimensions=DIMENSIONS):
    if len(vector) != dimensions or any(
        isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
        for x in vector
    ):
        raise ValueError(f"Expected {dimensions} finite vector values")
    return list(vector)


@dataclass(frozen=True)
class SearchConfig:
    vector_candidates: int = 50
    model_version: str = MODEL
    dimensions: int = DIMENSIONS

    def __post_init__(self):
        if self.vector_candidates < 1 or self.dimensions < 1 or not self.model_version:
            raise ValueError("Invalid search configuration")


def query_text(request: RetrievalRequest) -> str:
    parts = [request.question]
    for interaction in request.history:
        parts.extend((f"Clarification: {interaction.clarification}", f"Reply: {interaction.reply}"))
    return "\n".join(parts)


def build_request(request: RetrievalRequest, mode: str, config: SearchConfig, vector=None) -> dict:
    if mode not in {"lexical", "vector", "hybrid"}:
        raise ValueError("Unsupported search mode")

    def literal(value):
        return value.replace("'", "''")

    body = {
        "filter": f"target eq '{literal(request.target)}' and knowledge_version eq '{literal(request.knowledge_version)}' and embedding_model eq '{literal(config.model_version)}'",
        "top": request.max_items,
        "select": "id,target,knowledge_version,embedding_model,content,provenance,dependency_ids",
    }
    if mode in {"lexical", "hybrid"}:
        body["search"] = query_text(request)
        body["searchFields"] = "content,classification"
    if mode in {"vector", "hybrid"}:
        if vector is None:
            raise ValueError("Vector is required")
        body["vectorQueries"] = [
            {
                "kind": "vector",
                "vector": validate_vector(vector, config.dimensions),
                "fields": "embedding",
                "k": config.vector_candidates,
            }
        ]
    return body


class AzureSearchRetriever:
    """Run-bound adapter: the shared retrieval request itself carries no run ID."""

    def __init__(
        self,
        transport: SearchTransport,
        embedder: Embedder,
        run_id: UUID,
        count_tokens: Callable[[str], int],
        config: SearchConfig = SearchConfig(),
        mode: str = "hybrid",
    ):
        self.transport, self.embedder, self.run_id = transport, embedder, run_id
        self.count_tokens, self.config, self.mode = count_tokens, config, mode

    async def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        query = query_text(request)
        vector = None
        if self.mode in {"vector", "hybrid"}:
            embedding = await self.embedder.embed(
                EmbeddingRequest(
                    run_id=self.run_id, texts=(query,), model_version=self.config.model_version
                )
            )
            if len(embedding.vectors) != 1:
                raise ValueError("Embedder returned an unexpected vector count")
            vector = embedding.vectors[0]
        body = build_request(request, self.mode, self.config, vector)
        response = await self.transport.search(body)
        if (
            not isinstance(response, dict)
            or not isinstance(response.get("value"), list)
            or len(response["value"]) > request.max_items
        ):
            raise ValueError("Malformed Search response")
        items, limits, used, seen = [], [], 0, set()
        for rank, row in enumerate(response["value"], 1):
            if not isinstance(row, dict) or any(
                not isinstance(row.get(k), str) or not row[k]
                for k in ("id", "target", "knowledge_version", "content", "provenance")
            ):
                raise ValueError("Malformed Search document")
            if (
                row["target"] != request.target
                or row["knowledge_version"] != request.knowledge_version
                or row.get("embedding_model") != self.config.model_version
            ):
                raise ValueError("Search returned a mismatched target or release")
            if row["id"] in seen:
                raise ValueError("Search returned a duplicate knowledge ID")
            seen.add(row["id"])
            dependencies = row.get("dependency_ids")
            if not isinstance(dependencies, list) or any(
                not isinstance(dep, str) for dep in dependencies
            ):
                raise ValueError("Malformed dependency IDs")
            score = row.get("@search.score")
            if score is not None and (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
            ):
                raise ValueError("Malformed Search score")
            cost = self.count_tokens(row["content"])
            if not isinstance(cost, int) or isinstance(cost, bool) or cost < 0:
                raise ValueError("Invalid token count")
            if used + cost > request.token_budget:
                limits.append("token_budget")
                break
            used += cost
            items.append(
                KnowledgeItem(
                    knowledge_id=row["id"],
                    content=row["content"],
                    rank=rank,
                    provenance=row["provenance"],
                    score=score,
                    relationships=tuple(
                        Relationship(source_id=row["id"], relation="depends_on", target_id=dep)
                        for dep in dependencies
                    ),
                )
            )
        return RetrievalResult(items=tuple(items), queries=(query,), limits_reached=tuple(limits))


class EvidenceSearchRetriever:
    """Compose a run-scoped search with an embedder bound to its retrieval span."""

    def __init__(self, transport, embedder_for_span, recorder, count_tokens,
                 config=SearchConfig(), mode="hybrid", implementation_version="unknown"):
        self.transport = transport
        self.embedder_for_span = embedder_for_span
        self.recorder = recorder
        self.count_tokens = count_tokens
        self.config = config
        self.mode = mode
        self.implementation_version = implementation_version

    async def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        async with self.recorder.span("retrieval", attributes={
            "target": request.target, "knowledge_version": request.knowledge_version,
            "implementation_version": self.implementation_version
        }) as span:
            retriever = AzureSearchRetriever(
                self.transport, self.embedder_for_span(span.span_id), self.recorder.run_id,
                self.count_tokens, self.config, self.mode,
            )
            result = await retriever.retrieve(request)
            span.event("retrieval", {
                "knowledge_ids": [item.knowledge_id for item in result.items],
                "queries": list(result.queries),
                "items": [{"knowledge_id": item.knowledge_id, "rank": item.rank,
                           "score": item.score, "provenance": item.provenance}
                          for item in result.items],
                "limits_reached": list(result.limits_reached),
            })
            return result
