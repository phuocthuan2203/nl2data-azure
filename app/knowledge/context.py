"""Shared serialization and token accounting for rendered business knowledge."""

import json
from functools import lru_cache

import tiktoken


def knowledge_payload(items):
    """Render each identity once and reject conflicting duplicate facts."""
    unique = {}
    for item in items:
        value = item.model_dump(mode="json")
        old = unique.get(item.knowledge_id)
        if old is not None:
            # Rank and search score describe retrieval, not the knowledge itself.
            if any(old[key] != value[key] for key in ("content", "provenance", "relationships")):
                raise ValueError("Conflicting duplicate knowledge")
            continue
        unique[item.knowledge_id] = value
    return list(unique.values())


def knowledge_tokens(items, count_tokens):
    rendered = json.dumps(knowledge_payload(items), ensure_ascii=False)
    cost = count_tokens(rendered)
    if isinstance(cost, bool) or not isinstance(cost, int) or cost < 0:
        raise ValueError("Invalid token count")
    return cost


@lru_cache(maxsize=1)
def _encoding():
    return tiktoken.encoding_for_model("gpt-4.1-mini")


def default_count_tokens(text):
    return len(_encoding().encode(text))
