"""Search-seeded, directed graph retrieval with bounded prerequisite closure."""

import json
from dataclasses import dataclass

from app.contracts.models import KnowledgeItem, Relationship, RetrievalResult
from app.knowledge.graph.store import GraphStore


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class RetrievalConfig:
    seeds_per_need: int = 3
    total_seeds: int = 12
    depth: int = 2
    candidates: int = 60
    items: int = 12
    graph_calls: int = 240
    edges_per_node: int = 60
    hub_limit: int = 8

    def __post_init__(self):
        if any(not isinstance(v, int) or isinstance(v, bool) or v < 1 for v in vars(self).values()):
            raise ValueError("Retrieval limits must be positive integers")


@dataclass(frozen=True)
class DetailedRetrieval:
    result: RetrievalResult
    seed_evidence: tuple[dict, ...]
    paths: tuple[dict, ...]
    missing: tuple[str, ...]
    tokens: int


class GraphRetriever:
    def __init__(self, search, graph: GraphStore, count_tokens, config=RetrievalConfig()):
        self.search, self.graph, self.count_tokens, self.config = search, graph, count_tokens, config

    async def retrieve(self, request):
        return (await self.retrieve_detailed(request)).result

    async def retrieve_detailed(self, request):
        if (request.target, request.knowledge_version) != (self.graph.target, self.graph.version):
            raise ValueError("Graph target or release mismatch")
        cfg = self.config
        scope = f"{request.target}:{request.knowledge_version}"
        needs = request.needs or (request.question,)
        evidence, queries, limits, missing, results = [], [], [], [], []
        for need in needs:
            search_request = request.model_copy(update={
                "question": f"{request.question}\nKnowledge need: {need}" if request.needs else request.question,
                "needs": (), "max_items": cfg.seeds_per_need, "token_budget": 2**31 - 1,
            })
            result = await self.search.retrieve(search_request)
            if len(result.items) > cfg.seeds_per_need or len({item.knowledge_id for item in result.items}) != len(result.items):
                raise ValueError("Invalid search seed response")
            queries.extend(result.queries)
            results.append(result.items)
            limits.extend(result.limits_reached)
            evidence.append({"need": need, "queries": list(result.queries), "candidates": [
                {"id": item.knowledge_id, "rank": item.rank, "score": item.score} for item in result.items],
                "selected_seeds": []})
            if not result.items:
                missing.append(f"no_seed:{need}")
        seeds = []
        seen_seeds = set()
        for index in range(cfg.seeds_per_need):
            for need_index, items in enumerate(results):
                if index >= len(items):
                    continue
                item = items[index]
                if item.knowledge_id not in seen_seeds and len(seeds) >= cfg.total_seeds:
                    limits.append("total_seeds")
                    continue
                evidence[need_index]["selected_seeds"].append(item.knowledge_id)
                if item.knowledge_id not in seen_seeds:
                    seeds.append(item)
                    seen_seeds.add(item.knowledge_id)
        # Search similarity is not evidence that a need has been fully satisfied.
        missing.extend(f"coverage_unverified:{need}" for need in needs)
        cache, edges_cache, calls = {}, {}, 0
        paths = []

        async def get(identifier):
            nonlocal calls
            if identifier not in cache:
                if len(cache) >= cfg.candidates or calls >= cfg.graph_calls:
                    raise Limit("candidate_or_call_budget")
                calls += 1
                node = await self.graph.get(identifier)
                if node is not None and (node["target"], node["version"]) != (request.target, request.knowledge_version):
                    raise ValueError("Graph vertex scope mismatch")
                cache[identifier] = node
            return cache[identifier]

        async def edges(identifier):
            nonlocal calls
            if identifier not in edges_cache:
                if calls >= cfg.graph_calls:
                    raise Limit("graph_call_budget")
                calls += 1
                rows, more = await self.graph.edges(identifier, "DEPENDS_ON", "out", cfg.edges_per_node)
                if more:
                    raise Limit("dependency_edge_budget")
                if any(row["label"] != "DEPENDS_ON" or row["source"] != identifier or not row["target"].startswith(f"{scope}:KnowledgeUnit:") for row in rows):
                    raise ValueError("Invalid dependency edge")
                edges_cache[identifier] = rows
            return edges_cache[identifier]

        selected = {}
        selected_paths = []
        tokens = 0
        for seed in seeds:
            identifier = f"{scope}:KnowledgeUnit:{seed.knowledge_id}"
            closure, closure_paths, visiting, omitted = {}, [], set(), []

            async def visit(node_id, path):
                if node_id in closure or node_id in selected:
                    return
                if node_id in visiting:
                    raise ValueError("Cycle in dependency graph")
                node = await get(node_id)
                if node is None or node["label"] != "KnowledgeUnit":
                    raise Limit(f"missing_graph_vertex:{node_id}")
                visiting.add(node_id)
                props = node["properties"]
                if node_id != f'{scope}:KnowledgeUnit:{props["knowledge_id"]}':
                    raise ValueError("Knowledge identity mismatch")
                dependencies = await edges(node_id)
                overview = props["content"]["classification"] == "authoritative entity definition / schema-enforced primary-key grain"
                for edge in dependencies:
                    role = edge["properties"]["role"]
                    target_id = edge["target"]
                    target_key = target_id.rsplit(":", 1)[-1]
                    if overview and role != "scope limitation only" and target_key not in seen_seeds:
                        omitted.append(f"overview_dependency_not_selected:{props['knowledge_id']}:{target_key}")
                        continue
                    next_path = path + [{"source": node_id, "relation": "DEPENDS_ON", "target": target_id, "role": role}]
                    await visit(target_id, next_path)
                    closure_paths.append({"seed": seed.knowledge_id, "path": next_path})
                visiting.remove(node_id)
                closure[node_id] = node

            try:
                await visit(identifier, [])
                combined = {**selected, **closure}
                if len(combined) > min(request.max_items, cfg.items):
                    raise Limit("context_item_budget")
                rendered = _render(combined, edges_cache)
                cost = self.count_tokens(rendered)
                if isinstance(cost, bool) or not isinstance(cost, int) or cost < 0:
                    raise ValueError("Invalid token count")
                if cost > request.token_budget:
                    raise Limit("context_token_budget")
                selected, tokens = combined, cost
                selected_paths.extend(closure_paths)
                missing.extend(omitted)
                paths.append({"seed": seed.knowledge_id, "path": []})
            except Limit as error:
                limits.append(str(error))
                missing.append(f"incomplete_seed:{seed.knowledge_id}:{error}")
        paths.extend(selected_paths)
        items = _items(selected, edges_cache)
        result = RetrievalResult(items=tuple(items), queries=tuple(queries), limits_reached=tuple(dict.fromkeys(limits + missing)))
        return DetailedRetrieval(result, tuple(evidence), tuple(paths), tuple(missing), tokens)


class Limit(Exception):
    pass


def _items(selected, edges_cache):
    items = []
    for rank, node in enumerate(selected.values(), 1):
        properties = node["properties"]
        selected_edges = [e for e in edges_cache.get(node["id"], []) if e["target"] in selected]
        dependencies = {e["target"].rsplit(":", 1)[-1] for e in selected_edges}
        content = dict(properties["content"])
        content["dependencies"] = [d for d in content["dependencies"] if d["knowledge_id"] in dependencies]
        relationships = tuple(Relationship(source_id=properties["knowledge_id"], relation="depends_on", target_id=e["target"].rsplit(":", 1)[-1]) for e in selected_edges)
        items.append(KnowledgeItem(knowledge_id=properties["knowledge_id"], rank=rank,
                                   content=_json(content), provenance=_json(properties["provenance"]),
                                   relationships=relationships))
    return items


def _render(selected, edges_cache):
    return _json([item.model_dump(mode="json") for item in _items(selected, edges_cache)])
