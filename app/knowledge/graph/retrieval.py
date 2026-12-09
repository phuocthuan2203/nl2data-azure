"""Search-seeded, directed graph retrieval with bounded prerequisite closure."""

import asyncio
import json
import re
import time
from collections import deque
from dataclasses import dataclass
from fractions import Fraction

from app.contracts.models import KnowledgeItem, Relationship, RetrievalResult
from app.knowledge.graph.store import GraphStore
from app.knowledge.context import knowledge_tokens


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


SEARCH_CONCURRENCY = 4


async def _search_seeds(search, requests, slots, seed_limit):
    """Run a bounded window, consuming results and failures in request order."""
    async def retrieve(request):
        async with slots:
            result = await search.retrieve(request)
            if len(result.items) > seed_limit or len({item.knowledge_id for item in result.items}) != len(result.items):
                raise ValueError("Invalid search seed response")
            return result

    results = []
    for start in range(0, len(requests), SEARCH_CONCURRENCY):
        tasks = [asyncio.create_task(retrieve(request))
                 for request in requests[start:start + SEARCH_CONCURRENCY]]
        try:
            for task in tasks:
                results.append(await task)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    return results


@dataclass(frozen=True)
class RetrievalConfig:
    seeds_per_need: int = 5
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
    target: str
    version: str
    result: RetrievalResult
    seed_evidence: tuple[dict, ...]
    paths: tuple[dict, ...]
    missing: tuple[str, ...]
    tokens: int
    provenance: dict
    selection: tuple[dict, ...] = ()


class GraphRetriever:
    def __init__(self, search, graph: GraphStore, count_tokens, config=RetrievalConfig(), *, search_slots=None):
        self.search, self.graph, self.count_tokens, self.config = search, graph, count_tokens, config
        self.search_slots = search_slots if search_slots is not None else asyncio.Semaphore(SEARCH_CONCURRENCY)

    async def retrieve(self, request):
        return (await self.retrieve_detailed(request)).result

    async def retrieve_detailed(self, request, previous=None):
        if (request.target, request.knowledge_version) != (self.graph.target, self.graph.version):
            raise ValueError("Graph target or release mismatch")
        if previous is not None and (previous.target, previous.version) != (request.target, request.knowledge_version):
            raise ValueError("Retrieval history scope mismatch")
        cfg = self.config
        scope = f"{request.target}:{request.knowledge_version}"
        needs = request.needs or (request.question,)
        search_words = {word for word in re.findall(r"[a-z0-9]+", " ".join((request.question, *needs)).lower()) if len(word) >= 4 and word not in {"what", "which", "that", "with", "from", "show", "need", "original", "question"}}
        evidence, queries, limits, missing, results = [], [], [], [], []
        requests, lane_counts = [], []
        for need in needs:
            search_request = request.model_copy(update={
                "question": f"{request.question}\nKnowledge need: {need}" if request.needs else request.question,
                "needs": (), "max_items": cfg.seeds_per_need, "token_budget": 2**31 - 1,
            })
            requests.append(search_request)
            focused = request.needs and need.strip().casefold() != request.question.strip().casefold()
            if focused:
                requests.append(search_request.model_copy(update={"question": need}))
            lane_counts.append(2 if focused else 1)
        search_results = iter(await _search_seeds(self.search, requests, self.search_slots, cfg.seeds_per_need))
        for need, lane_count in zip(needs, lane_counts):
            result = next(search_results)
            queries.extend(result.queries)
            limits.extend(result.limits_reached)
            lanes = [result.items]
            if lane_count == 2:
                focused = next(search_results)
                lanes.append(focused.items)
                queries.extend(focused.queries)
                limits.extend(focused.limits_reached)
            merged, seen = [], set()
            for index in range(cfg.seeds_per_need):
                for lane in lanes:
                    if index < len(lane) and lane[index].knowledge_id not in seen:
                        merged.append(lane[index])
                        seen.add(lane[index].knowledge_id)
            if len(merged) > cfg.seeds_per_need:
                limits.append("per_need_seed_budget")
            merged = tuple(merged[:cfg.seeds_per_need])
            results.append(merged)
            evidence.append({"need": need, "queries": list(result.queries), "candidates": [
                {"id": item.knowledge_id, "rank": item.rank, "score": item.score} for item in merged],
                "selected_seeds": []})
            if len(lanes) > 1:
                evidence[-1]["queries"].extend(focused.queries)
            if not merged:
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
        if previous is not None:
            reused = []
            for (_, _, key), occurrences in previous.by_identity().items():
                if key in seen_seeds:
                    continue
                statement = json.loads(occurrences[0].content)["statement"]
                words = set(re.findall(r"[a-z0-9]+", statement.lower()))
                if len(words & search_words) < 2:
                    continue
                if len(seeds) >= cfg.total_seeds:
                    limits.append("total_seeds")
                    break
                seeds.append(KnowledgeItem(knowledge_id=key, content="", rank=1, provenance=""))
                seen_seeds.add(key)
                reused.append(key)
            evidence.append({"need": "history_reuse", "queries": [], "candidates": [], "selected_seeds": reused})
        # Search similarity is not evidence that a need has been fully satisfied.
        missing.extend(f"coverage_unverified:{need}" for need in needs)
        cache, edges_cache, traversal_cache, calls = {}, {}, {}, 0
        paths = []
        schema_steps = 0
        expansion_paths, pending = {}, []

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

        async def traverse(identifier, label, direction, limit):
            nonlocal calls
            key = (identifier, label, direction, limit)
            if key not in traversal_cache:
                if calls >= cfg.graph_calls:
                    raise Limit("graph_call_budget")
                calls += 1
                rows, more = await self.graph.edges(identifier, label, direction, limit)
                endpoint = "source" if direction == "out" else "target"
                if len(rows) > limit or any(row["label"] != label or row[endpoint] != identifier or not row["source"].startswith(scope + ":") or not row["target"].startswith(scope + ":") for row in rows):
                    raise ValueError("Invalid graph traversal response")
                traversal_cache[key] = rows, more
            return traversal_cache[key]

        async def edges(identifier):
            if identifier not in edges_cache:
                rows, more = await traverse(identifier, "DEPENDS_ON", "out", cfg.edges_per_node)
                if more:
                    raise Limit("dependency_edge_budget")
                if any(not row["target"].startswith(f"{scope}:KnowledgeUnit:") for row in rows):
                    raise ValueError("Invalid dependency edge")
                edges_cache[identifier] = rows
            return edges_cache[identifier]

        async def walk_schema(seed_key, start, initial_path):
            # Follow only FK/PK columns when crossing a table; never enumerate
            # unrelated columns as context or infer a business relationship.
            nonlocal schema_steps
            queue = deque([(start, initial_path, frozenset({start}))])
            while queue:
                if schema_steps >= cfg.graph_calls:
                    raise Limit("schema_walk_budget")
                schema_steps += 1
                current, path, visited = queue.popleft()
                if len(path) >= cfg.depth:
                    continue
                node = await get(current)
                if node is None:
                    raise ValueError("Missing schema vertex")
                traversals = (("REFERENCES", "out"), ("REFERENCES", "in"), ("HAS_COLUMN", "in")) if node["label"] == "Column" else (("HAS_COLUMN", "out"),) if node["label"] == "Table" else ()
                structural_columns = set()
                if node["label"] == "Table":
                    for constraint in node["properties"]["constraints"]:
                        if constraint["constraint_type"] in {"PRIMARY KEY", "FOREIGN KEY"}:
                            structural_columns.update(constraint["columns"])
                for label, direction in traversals:
                    found, more = await traverse(current, label, direction, cfg.edges_per_node)
                    if more:
                        limits.append("schema_edge_budget")
                        continue
                    for edge in found:
                        next_id = edge["target"] if direction == "out" else edge["source"]
                        if next_id in visited:
                            continue
                        if node["label"] == "Table" and next_id.rsplit(".", 1)[-1] not in structural_columns:
                            continue
                        step = {"source": edge["source"], "relation": label, "target": edge["target"], "direction": direction}
                        if label == "REFERENCES":
                            step.update(constraint=edge["properties"]["constraint"], position=edge["properties"]["position"])
                        next_path = path + [step]
                        if label == "REFERENCES":
                            paths.append({"seed": seed_key, "path": next_path})
                        queue.append((next_id, next_path, visited | {next_id}))

        selected = {}
        selected_paths = []
        selection = []

        async def warm_dependencies(node_id, visiting):
            if node_id in visiting:
                raise ValueError("Cycle in dependency graph")
            node = await get(node_id)
            if node is None or node["label"] != "KnowledgeUnit":
                raise Limit(f"missing_graph_vertex:{node_id}")
            visiting.add(node_id)
            for edge in await edges(node_id):
                await warm_dependencies(edge["target"], visiting)
            visiting.remove(node_id)

        # Reserve calls for mandatory seed closure before optional schema expansion.
        for seed in seeds:
            try:
                await warm_dependencies(f"{scope}:KnowledgeUnit:{seed.knowledge_id}", set())
            except Limit:
                pass  # Closure construction below records the exact failure.
        for seed in seeds:
            identifier = f"{scope}:KnowledgeUnit:{seed.knowledge_id}"
            # Shared columns yield candidates, never semantic relationships. Only
            # columns explicitly mentioned by table or field are expanded.
            if seed.knowledge_id in expansion_paths:
                continue
            try:
                mappings, more = await traverse(identifier, "USES_COLUMN", "out", cfg.edges_per_node)
                if more:
                    limits.append("mapping_edge_budget")
                    continue
                for mapping in mappings:
                    column = mapping["target"]
                    name = column.rsplit(":", 1)[-1]
                    parts = name.split(".")
                    if len(parts) != 3:
                        raise ValueError("Invalid column identity")
                    table, field = parts[1], parts[2]
                    terms = set(re.findall(r"[a-z0-9]+", field.lower())) - {"id"}
                    if table.lower() not in search_words and not (terms & search_words):
                        continue
                    column_node = await get(column)
                    if column_node is None or column_node["label"] != "Column":
                        raise ValueError("Missing mapped column")
                    mapping_path = [{"source": identifier, "relation": "USES_COLUMN", "target": column}]
                    paths.append({"seed": seed.knowledge_id, "path": mapping_path})
                    if cfg.depth < 2:
                        continue
                    if cfg.depth > 2:
                        await walk_schema(seed.knowledge_id, column, mapping_path)
                    reverse, more = await traverse(column, "USES_COLUMN", "in", cfg.hub_limit)
                    if more:
                        limits.append(f"shared_column_hub:{name}")
                        reverse = []
                    for direction in ("out", "in"):
                        references, more = await traverse(column, "REFERENCES", direction, cfg.edges_per_node)
                        if more:
                            limits.append("reference_edge_budget")
                            continue
                        for edge in references:
                            paths.append({"seed": seed.knowledge_id, "path": mapping_path + [{
                                "source": edge["source"], "relation": "REFERENCES", "target": edge["target"],
                                "direction": direction, "constraint": edge["properties"]["constraint"],
                                "position": edge["properties"]["position"]}]})
                    for edge in reverse:
                        candidate_id = edge["source"]
                        candidate_key = candidate_id.rsplit(":", 1)[-1]
                        if candidate_key in seen_seeds or candidate_key in expansion_paths:
                            continue
                        node = await get(candidate_id)
                        if node is None or node["label"] != "KnowledgeUnit":
                            raise ValueError("Missing reverse mapping knowledge")
                        words = set(re.findall(r"[a-z0-9]+", node["properties"]["content"]["statement"].lower()))
                        if len(words & search_words) < 2:
                            continue
                        expansion_paths[candidate_key] = mapping_path + [{"source": candidate_id, "relation": "USES_COLUMN", "target": column, "direction": "in", "reason": "query_term_overlap_candidate"}]
                        pending.append(candidate_key)
            except Limit as error:
                limits.append(str(error))
                missing.append(f"expansion_incomplete:{seed.knowledge_id}:{error}")

        seed_ranks = {}
        for evidence_row in evidence:
            for candidate in evidence_row["candidates"]:
                seed_ranks.setdefault(candidate["id"], []).append(
                    (evidence_row["need"], candidate["rank"]))

        def words(text):
            # Prefix matching handles simple inflections without domain-specific terms.
            ignored = {"the", "and", "for", "are", "how", "many", "what", "which", "with", "from", "does", "have", "that", "this"}
            return {word[:3] for word in re.findall(r"[a-z0-9]+", text.lower())
                    if len(word) >= 3 and word not in ignored}

        question_words = words(request.question)
        need_words = [words(need) for need in needs]
        groups = []
        all_candidates = seeds + [KnowledgeItem(knowledge_id=key, content="", rank=1, provenance="") for key in pending]
        for seed in all_candidates:
            closure, closure_paths, visiting = {}, [], set()
            identifier = f"{scope}:KnowledgeUnit:{seed.knowledge_id}"

            async def visit(node_id, path):
                if node_id in closure:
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
                actual = {e["target"].rsplit(":", 1)[-1]: e["properties"]["role"] for e in dependencies}
                expected = {dep["knowledge_id"]: dep["role"] for dep in props["content"]["dependencies"]}
                if len(actual) != len(dependencies) or actual != expected:
                    raise Limit(f"dependency_mismatch:{props['knowledge_id']}")
                # Roles are not sufficiently specific to prove an overview edge optional.
                # Preserve every canonical prerequisite, including scope limitations.
                for edge in dependencies:
                    step = {"source": node_id, "relation": "DEPENDS_ON", "target": edge["target"], "role": edge["properties"]["role"]}
                    next_path = path + [step]
                    await visit(edge["target"], next_path)
                    closure_paths.append({"seed": seed.knowledge_id, "path": next_path})
                visiting.remove(node_id)
                closure[node_id] = node

            try:
                await visit(identifier, [])
                content = closure[identifier]["properties"]["content"]
                terms = words(content["statement"])
                q_overlap = len(terms & question_words)
                overlaps = [len(terms & need) for need in need_words]
                ranks = seed_ranks.get(seed.knowledge_id, [])
                best_rank = min((rank for _, rank in ranks), default=cfg.seeds_per_need + 1)
                groups.append({"seed": seed, "closure": closure, "paths": closure_paths,
                               "q_overlap": q_overlap, "overlaps": overlaps, "rank": best_rank,
                               "specificity": Fraction(q_overlap * q_overlap, max(1, len(terms)))})
            except Limit as error:
                limits.append(str(error))
                missing.append(f"incomplete_seed:{seed.knowledge_id}:{error}")
                selection.append({"id": seed.knowledge_id, "decision": "rejected", "reason": str(error)})

        covered = [Fraction(0) for _ in needs]
        while groups:
            def priority(group):
                coverage = [Fraction(overlap, max(1, len(need_words[i])))
                            for i, overlap in enumerate(group["overlaps"])]
                improvement = sum((max(Fraction(0), score - covered[i])
                                   for i, score in enumerate(coverage)), Fraction(0))
                return (-improvement, -group["q_overlap"], -group["specificity"], -max(group["overlaps"], default=0),
                        group["rank"], group["seed"].knowledge_id)
            group = min(groups, key=priority)
            groups.remove(group)
            seed = group["seed"]
            combined = {**selected, **group["closure"]}
            reason = None
            cost = knowledge_tokens(_items(combined, edges_cache), self.count_tokens)
            if len(combined) > min(request.max_items, cfg.items):
                reason = "context_item_budget"
            elif cost > request.token_budget:
                reason = "context_token_budget"
            decision = {"id": seed.knowledge_id, "question_overlap": group["q_overlap"],
                        "need_overlaps": group["overlaps"], "search_rank": group["rank"],
                        "specificity_numerator": group["specificity"].numerator,
                        "specificity_denominator": group["specificity"].denominator,
                        "candidate_tokens": cost,
                        "added_ids": [node["properties"]["knowledge_id"]
                                      for key, node in group["closure"].items() if key not in selected]}
            if reason:
                limits.append(reason)
                missing.append(f"incomplete_seed:{seed.knowledge_id}:{reason}")
                selection.append({**decision, "decision": "rejected", "reason": reason})
                continue
            selected = combined
            covered = [max(covered[i], Fraction(overlap, max(1, len(need_words[i]))))
                       for i, overlap in enumerate(group["overlaps"])]
            selected_paths.extend(group["paths"])
            paths.append({"seed": seed.knowledge_id, "path": expansion_paths.get(seed.knowledge_id, [])})
            selection.append({**decision, "decision": "selected", "reason": "relevance_and_budget"})
        paths.extend(selected_paths)
        result = RetrievalResult(items=tuple(_items(selected, edges_cache)), queries=tuple(queries),
                                 limits_reached=tuple(dict.fromkeys(limits + missing)))
        tokens = knowledge_tokens(result.items, self.count_tokens)
        if tokens > request.token_budget:
            raise ValueError("Empty knowledge payload exceeds token budget")
        selected_keys = {node["properties"]["knowledge_id"] for node in selected.values()}
        paths = [path for path in paths if path["seed"] in selected_keys]
        provenance = {node["properties"]["knowledge_id"]: node["properties"]["provenance"] for node in selected.values()}
        return DetailedRetrieval(request.target, request.knowledge_version, result, tuple(evidence), tuple(paths), tuple(missing), tokens, provenance, tuple(selection))


class Limit(Exception):
    pass


def _items(selected, edges_cache):
    items = []
    for rank, node in enumerate(selected.values(), 1):
        properties = node["properties"]
        selected_edges = [e for e in edges_cache.get(node["id"], []) if e["target"] in selected]
        dependencies = {e["target"].rsplit(":", 1)[-1] for e in selected_edges}
        content = dict(properties["content"])
        content["dependencies"] = [{"knowledge_id": d["knowledge_id"], "role": d["role"]} for d in content["dependencies"] if d["knowledge_id"] in dependencies]
        provenance = properties["provenance"]
        provenance_reference = {key: provenance[key] for key in ("canonical_release", "canonical_file", "knowledge_id")}
        relationships = tuple(Relationship(source_id=properties["knowledge_id"], relation="depends_on", target_id=e["target"].rsplit(":", 1)[-1]) for e in selected_edges)
        items.append(KnowledgeItem(knowledge_id=properties["knowledge_id"], rank=rank,
                                   content=_json(content), provenance=_json(provenance_reference),
                                   relationships=relationships))
    return items


class EvidenceGraphRetriever:
    """Record complete retrieval decisions in a run-scoped evidence span."""

    def __init__(self, retriever, recorder):
        self.retriever, self.recorder = retriever, recorder
        self.count_tokens = retriever.count_tokens

    async def retrieve(self, request):
        return (await self.retrieve_detailed(request)).result

    async def retrieve_detailed(self, request, previous=None):
        async with self.recorder.span("graph_retrieval", attributes={"target": request.target, "knowledge_version": request.knowledge_version}) as span:
            graph = self.retriever.graph
            measured = _MeasuredGraph(graph)
            retriever = GraphRetriever(self.retriever.search, measured, self.retriever.count_tokens,
                                       self.retriever.config, search_slots=self.retriever.search_slots)
            try:
                detailed = await retriever.retrieve_detailed(request, previous=previous)
            except BaseException:
                span.event("graph_transport", {"calls": measured.calls, "failures": measured.failures,
                                               "seconds": measured.seconds})
                raise
            span.event("graph_retrieval", {
                "queries": list(detailed.result.queries),
                "seed_evidence": list(detailed.seed_evidence),
                "paths": list(detailed.paths),
                "missing": list(detailed.missing),
                "limits": list(detailed.result.limits_reached),
                "selected_ids": [item.knowledge_id for item in detailed.result.items],
                "context_tokens": detailed.tokens,
                "selection": list(detailed.selection),
            })
            span.event("graph_transport", {"calls": measured.calls, "failures": measured.failures,
                                           "seconds": measured.seconds})
            return detailed


class _MeasuredGraph:
    def __init__(self, graph):
        self.graph = graph
        self.target, self.version = graph.target, graph.version
        self.calls, self.failures, self.seconds = 0, 0, 0.0

    async def _call(self, method, *args):
        self.calls += 1
        start = time.monotonic()
        try:
            return await method(*args)
        except BaseException:
            self.failures += 1
            raise
        finally:
            self.seconds += time.monotonic() - start

    async def get(self, identifier):
        return await self._call(self.graph.get, identifier)

    async def edges(self, identifier, label, direction, limit):
        return await self._call(self.graph.edges, identifier, label, direction, limit)
