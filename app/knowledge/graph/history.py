"""Run-local immutable retrieval history, keyed by target, version and K-ID."""

import json
from dataclasses import dataclass

from app.knowledge.graph.retrieval import DetailedRetrieval


@dataclass(frozen=True)
class RetrievalHistory:
    target: str
    version: str
    records: tuple[DetailedRetrieval, ...] = ()

    def append(self, target: str, version: str, record: DetailedRetrieval):
        if (target, version) != (self.target, self.version) or (record.target, record.version) != (self.target, self.version):
            raise ValueError("Retrieval history scope mismatch")
        for item in record.result.items:
            reference = json.loads(item.provenance)
            if reference.get("canonical_release") != version or reference.get("knowledge_id") != item.knowledge_id:
                raise ValueError("Knowledge identity or version mismatch")
            if item.knowledge_id not in record.provenance:
                raise ValueError("Missing full provenance")
        return RetrievalHistory(self.target, self.version, self.records + (record,))

    async def retrieve_next(self, retriever, request):
        record = await retriever.retrieve_detailed(request, previous=self)
        return self.append(request.target, request.knowledge_version, record)

    @property
    def context_version(self):
        return len(self.records)

    @property
    def active(self):
        return self.records[-1].result if self.records else None

    def by_identity(self):
        """Preserve every occurrence; callers must not resolve conflicts by recency."""
        merged = {}
        for record in self.records:
            for item in record.result.items:
                key = (self.target, self.version, item.knowledge_id)
                merged.setdefault(key, []).append(item)
        return {key: tuple(items) for key, items in merged.items()}
