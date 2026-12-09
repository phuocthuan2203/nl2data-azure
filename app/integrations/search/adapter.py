"""Azure AI Search request construction and shared retrieval adapter."""

import json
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
from app.knowledge.context import knowledge_tokens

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


def compact_repeated_prerequisites(item, selected):
    """Reference an identical prerequisite already present in earlier context."""
    seen = {}

    def collect(dependencies):
        if not isinstance(dependencies, list):
            return
        for dep in dependencies:
            if not isinstance(dep, dict) or "statement" not in dep or "knowledge_id" not in dep:
                continue
            seen.setdefault(dep["knowledge_id"], []).append({k: v for k, v in dep.items() if k != "role"})
            collect(dep.get("dependencies"))

    for previous in selected:
        try:
            content = json.loads(previous.content)
        except (TypeError, ValueError):
            continue
        if isinstance(content, dict):
            collect(content.get("dependencies"))
    if not seen:
        return item
    try:
        content = json.loads(item.content)
    except (TypeError, ValueError):
        return item
    if not isinstance(content, dict) or not isinstance(content.get("dependencies"), list):
        return item

    def compact(dependencies):
        result = []
        for dep in dependencies:
            if not isinstance(dep, dict):
                result.append(dep)
                continue
            fact = {k: v for k, v in dep.items() if k != "role"}
            if "role" in dep and fact in seen.get(dep.get("knowledge_id"), []):
                result.append({"knowledge_id": dep["knowledge_id"], "role": dep["role"],
                               "reference": "previously_included_prerequisite"})
            else:
                dep = dict(dep)
                if isinstance(dep.get("dependencies"), list):
                    dep["dependencies"] = compact(dep["dependencies"])
                result.append(dep)
        return result

    updated = compact(content["dependencies"])
    if updated == content["dependencies"]:
        return item
    content["dependencies"] = updated
    return item.model_copy(update={"content": json.dumps(content, ensure_ascii=False,
                                                          sort_keys=True, separators=(",", ":"))})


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
        items, limits, seen = [], [], set()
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
            item = KnowledgeItem(
                knowledge_id=row["id"], content=row["content"], rank=rank,
                provenance=row["provenance"], score=score,
                relationships=tuple(Relationship(source_id=row["id"], relation="depends_on",
                                                 target_id=dep) for dep in dependencies),
            )
            item = compact_repeated_prerequisites(item, items)
            if knowledge_tokens((*items, item), self.count_tokens) > request.token_budget:
                limits.append("token_budget")
                limits.append(f"token_budget:{item.knowledge_id}")
                continue
            items.append(item)
        if knowledge_tokens(items, self.count_tokens) > request.token_budget:
            raise ValueError("Empty knowledge payload exceeds token budget")
        return RetrievalResult(items=tuple(items), queries=(query,), limits_reached=tuple(dict.fromkeys(limits)))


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
                _EvidenceTransport(self.transport, self.recorder, span.span_id),
                self.embedder_for_span(span.span_id), self.recorder.run_id,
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


class _EvidenceTransport:
    def __init__(self, transport, recorder, parent_span_id):
        self.transport, self.recorder, self.parent_span_id = transport, recorder, parent_span_id

    async def search(self, body):
        import asyncio

        from app.application.deadline import run_deadline
        from app.integrations.search.transport import SEARCH_MAX_ATTEMPTS, SearchTransportError

        async with self.recorder.span("search.transport", parent_span_id=self.parent_span_id) as span:
            for attempt in range(1, SEARCH_MAX_ATTEMPTS + 1):
                try:
                    result = await self.transport.search(body)
                except Exception as exc:
                    category = (exc.category if isinstance(exc, SearchTransportError) else
                                "timeout" if isinstance(exc, TimeoutError) else "other")
                    span.event("search_attempt", {"attempt": attempt, "status": "error",
                                                  "category": category})
                    if not isinstance(exc, SearchTransportError) or not exc.retryable or attempt == SEARCH_MAX_ATTEMPTS:
                        span.event("search_error", {"category": category})
                        raise
                    deadline = run_deadline.get()
                    delay = 0.25
                    if deadline is not None and deadline - asyncio.get_running_loop().time() <= delay:
                        span.event("search_error", {"category": category})
                        raise
                    await asyncio.sleep(delay)
                else:
                    span.event("search_attempt", {"attempt": attempt, "status": "success"})
                    return result
