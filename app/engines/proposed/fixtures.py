"""Explicit deterministic retrieval fixture for development before WP-06."""

from app.contracts.models import RetrievalResult


class FixtureRetriever:
    def __init__(self, *, target, knowledge_version, items):
        self.target, self.knowledge_version, self.items = target, knowledge_version, tuple(items)

    async def retrieve(self, request):
        if (request.target, request.knowledge_version) != (self.target, self.knowledge_version):
            raise ValueError("Fixture target or knowledge version mismatch")
        selected, used, limits = [], 0, []
        for item in self.items:
            if len(selected) >= request.max_items:
                limits.append("max_items")
                break
            # Conservative fixture budget: one Unicode code point per token.
            cost = len(item.content)
            if used + cost > request.token_budget:
                limits.append("token_budget")
                break
            selected.append(item)
            used += cost
        return RetrievalResult(items=tuple(selected), queries=(request.question,),
                               limits_reached=tuple(limits))
