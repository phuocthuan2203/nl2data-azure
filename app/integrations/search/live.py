"""Resume the authorized Financial Search ingestion with a durable input ledger.

Run with tiktoken installed. The state file is private operational state and must
be retained across runs; deleting it would lose the enforced attempt budget.
"""

import asyncio
import fcntl
import hashlib
import json
import os
import subprocess
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import tiktoken
from azure.identity import AzureCliCredential
from azure.identity.aio import AzureCliCredential as AsyncAzureCliCredential

from app.contracts.models import EmbeddingRequest, RetrievalRequest
from app.integrations.llm.adapter import AzureModels, azure_client
from app.integrations.search.adapter import EvidenceSearchRetriever
from app.integrations.search.index import index_schema, upload_payload, verify_readback, verify_upload
from app.integrations.search.transport import AzureRestTransport
from app.knowledge.documents.projection import project
from app.observability.recorder import EvidenceRecorder

INDEX = os.environ.get("AZURE_SEARCH_INDEX", "nl2data-financial-v1")
SEARCH = os.environ.get("AZURE_SEARCH_ENDPOINT", "https://azure-experiment-search.search.windows.net").rstrip("/")
OPENAI = os.environ.get("AZURE_OPENAI_ENDPOINT", "https://azure-experiment-ai.cognitiveservices.azure.com").rstrip("/")
VERSION = "2025-09-01"
MODEL = "text-embedding-3-small"
STATE = Path(os.environ.get("NL2DATA_SEARCH_LEDGER", ".agent/wp04-live-recovery.json"))
LIMIT = 121


def write_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as out:
        json.dump(state, out, separators=(",", ":"))
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, path)


def read_state(path):
    if not path.exists():
        return {"version": 1, "run_id": str(uuid4()), "attempts": [], "vectors": {},
                "uploads": [], "spans": [], "usage": [], "results": {}}
    state = json.loads(path.read_text())
    if state.get("version") != 1 or not isinstance(state.get("attempts"), list):
        raise ValueError("Invalid recovery ledger")
    if state.get("index", "nl2data-financial-v1") != INDEX:
        raise ValueError("Recovery ledger belongs to another index")
    if "chunks" in state and "vectors" not in state:
        # The initial recovery run saved only complete-document vectors.
        state["vectors"] = state.pop("chunks")
    if len(state["attempts"]) > LIMIT:
        raise ValueError("Recovery budget exceeded")
    return state


def schema_matches(actual):
    expected = index_schema(INDEX)
    if actual.get("name") != INDEX:
        return False
    actual_fields = {f["name"]: f for f in actual.get("fields", [])}
    if set(actual_fields) != {f["name"] for f in expected["fields"]}:
        return False
    for field in expected["fields"]:
        got = actual_fields[field["name"]]
        for key in ("type", "key", "filterable", "searchable", "retrievable", "dimensions",
                    "analyzer", "vectorSearchProfile"):
            if key in field and got.get(key) != field[key]:
                return False
    vector = actual.get("vectorSearch", {})
    return any(a.get("name") == "knowledge-hnsw" and a.get("kind") == "hnsw"
               and a.get("hnswParameters", {}).get("metric") == "cosine"
               for a in vector.get("algorithms", [])) and any(
        p.get("name") == "knowledge-vector" and p.get("algorithm") == "knowledge-hnsw"
        for p in vector.get("profiles", []))


def missing_documents(documents, rows):
    expected = {d["id"]: d for d in documents}
    seen = set()
    for row in rows:
        key = row.get("id")
        if key in seen or key not in expected:
            raise ValueError("Existing index contains unknown or duplicate documents")
        seen.add(key)
        verify_readback([expected[key]], [row])
    return [d for d in documents if d["id"] not in seen]


def request(credential, method, path, body=None):
    token = credential.get_token("https://search.azure.com/.default").token
    req = Request(SEARCH + path + "?api-version=" + VERSION,
                  data=None if body is None else json.dumps(body).encode(), method=method,
                  headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=60) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Search HTTP {exc.code}") from None


def read_rows(cred):
    response = request(cred, "POST", f"/indexes/{INDEX}/docs/search", {
        "search": "*", "top": 1000,
        "select": "id,target,knowledge_version,embedding_model,content,classification,dependency_ids,provenance"})
    if "@odata.nextLink" in response or "@search.nextPageParameters" in response:
        raise ValueError("Readback requires pagination")
    return response["value"]


def retry_delay(headers):
    if not headers:
        return 0.0
    try:
        if headers.get("retry-after-ms") is not None:
            return max(0.0, float(headers["retry-after-ms"]) / 1000)
        if headers.get("retry-after") is not None:
            return max(0.0, float(headers["retry-after"]))
    except ValueError:
        try:
            when = parsedate_to_datetime(headers["retry-after"])
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            return max(0.0, (when - datetime.now(UTC)).total_seconds())
        except (KeyError, TypeError, ValueError, OverflowError):
            pass
    return 0.0


def deployment_limits():
    cmd = ["az", "cognitiveservices", "account", "deployment", "show", "-g",
           "rg-azure-experiment", "-n", "azure-experiment-ai", "--deployment-name", MODEL,
           "--query", "{model:properties.model.name,limits:properties.rateLimits}", "-o", "json"]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError("Could not read embedding deployment limits")
    data = json.loads(result.stdout)
    if data.get("model") != MODEL:
        raise ValueError("Unexpected embedding deployment model")
    limits = {x["key"]: x for x in data["limits"]}
    token = limits["token"]
    requests = limits["request"]
    if min(token["count"], token["renewalPeriod"], requests["count"],
           requests["renewalPeriod"]) <= 0:
        raise ValueError("Invalid deployment limits")
    return {"tokens": int(token["count"] * 0.95), "period": float(token["renewalPeriod"]),
            "interval": float(requests["renewalPeriod"]) / float(requests["count"]) + 0.5}


def estimate_tokens(text, encoding):
    # Azure admission may use a character-based estimate instead of billed tokens.
    return max(len(encoding.encode(text)), (len(text) + 3) // 4)


def pacing_delay(attempts, tokens, now, limits):
    period = limits["period"]
    active = [a for a in attempts if now - a["time"] < period]
    delay = max(0.0, limits["interval"] - (now - attempts[-1]["time"])) if attempts else 0.0
    while active and sum(a.get("estimate", a["tokens"]) for a in active) + tokens > limits["tokens"]:
        delay = max(delay, active.pop(0)["time"] + period + 1 - now)
    return max(0.0, delay)


class Evidence:
    def __init__(self, state, path):
        self.state, self.path = state, path

    async def save_span(self, span):
        if span.status != "running":
            self.state["spans"].append(span.model_dump(mode="json"))
            write_state(self.path, self.state)

    async def save_usage(self, usage):
        self.state["usage"].append(usage.model_dump(mode="json"))
        write_state(self.path, self.state)


class BudgetedEmbeddings:
    def __init__(self, underlying, state, path, encoding, limits):
        self.underlying, self.state, self.path, self.encoding = underlying, state, path, encoding
        self.limits = limits
        self.last_delay = 0.0

    async def create(self, **body):
        texts = body["input"]
        if len(texts) != 1:
            raise ValueError("Only one input per attempt is supported")
        tokens = len(self.encoding.encode(texts[0]))
        estimate = estimate_tokens(texts[0], self.encoding)
        if estimate > self.limits["tokens"]:
            raise ValueError("Complete document exceeds safe deployment rate limit")
        if len(self.state["attempts"]) >= LIMIT:
            raise RuntimeError("Embedding item budget exhausted")
        delay = max(pacing_delay(self.state["attempts"], estimate, time.time(), self.limits),
                    self.state.get("not_before", 0) - time.time())
        if delay:
            await asyncio.sleep(delay)
        self.state["attempts"].append({"time": time.time(), "tokens": tokens, "estimate": estimate})
        write_state(self.path, self.state)
        try:
            result = await self.underlying.create(**body)
            self.last_delay = 0.0
            return result
        except Exception as exc:
            headers = getattr(getattr(exc, "response", None), "headers", {})
            self.last_delay = retry_delay(headers)
            self.state["attempts"][-1].update({"status": getattr(exc, "status_code", None),
                                               "retry_after_seconds": self.last_delay})
            if self.last_delay:
                self.state["not_before"] = time.time() + self.last_delay
            write_state(self.path, self.state)
            raise



async def main():
    docs = project()
    encoding = tiktoken.encoding_for_model(MODEL)
    ledger_existed = STATE.exists()
    state = read_state(STATE)
    state["index"] = INDEX
    cred = AzureCliCredential()
    schema = request(cred, "GET", f"/indexes/{INDEX}")
    if not schema_matches(schema):
        raise ValueError("Existing index schema is incompatible")
    rows = read_rows(cred)
    if rows and not ledger_existed:
        raise RuntimeError("Existing data without recovery ledger: stop for manual provenance review")
    missing = missing_documents(docs, rows)
    write_state(STATE, state)
    # A saved vector is keyed by the SHA-256 of the entire canonical content.
    for row in rows:
        original = next(d for d in docs if d["id"] == row["id"])
        key = hashlib.sha256(original["content"].encode()).hexdigest()
        if key not in state["vectors"]:
            raise ValueError("Existing document lacks recorded embedding provenance")
    limits = deployment_limits()
    largest = max(estimate_tokens(d["content"], encoding) for d in missing) if missing else 0
    if largest > limits["tokens"]:
        raise RuntimeError(f"Deployment rate limit is insufficient: {largest} estimated tokens "
                           f"for one complete document versus {limits['tokens']} safe tokens")
    needed = sum(hashlib.sha256(d["content"].encode()).hexdigest() not in state["vectors"]
                 for d in missing) + sum(mode not in state["results"] for mode in ("vector", "hybrid"))
    if len(state["attempts"]) + needed > LIMIT:
        raise RuntimeError("Insufficient remaining embedding item budget")
    acred = AsyncAzureCliCredential()
    client = azure_client(OPENAI, acred, timeout=120)
    wrapped = BudgetedEmbeddings(client.embeddings, state, STATE, encoding, limits)
    # The SDK client itself has max_retries=0; the wrapper accounts every call.
    client.embeddings = wrapped
    run_id = UUID(state["run_id"])
    recorder = EvidenceRecorder(Evidence(state, STATE), run_id)
    def models(span=None):
        return AzureModels(client, recorder, max_attempts=1, timeout=120,
                           parent_span_id=span, implementation_version="wp04-live-recovery")
    try:
        for doc in missing:
            content = doc["content"]
            key = hashlib.sha256(content.encode()).hexdigest()
            if key not in state["vectors"]:
                response = await models().embed(EmbeddingRequest(
                    run_id=run_id, texts=(content,), model_version=MODEL))
                state["vectors"][key] = list(response.vectors[0])
                write_state(STATE, state)
            vector = state["vectors"][key]
            # Recheck all documents just before upload. Never overwrite a mismatch.
            latest_missing = {d["id"] for d in missing_documents(docs, read_rows(cred))}
            if doc["id"] in latest_missing:
                for attempt in range(4):
                    try:
                        result = request(cred, "POST", f"/indexes/{INDEX}/docs/index",
                                         upload_payload([doc], {doc["id"]: vector}))
                        verify_upload(result, {doc["id"]})
                        break
                    except RuntimeError as exc:
                        if str(exc) != "Search HTTP 503" or attempt == 3:
                            raise
                        delay = 30 * (2 ** attempt)
                        print(f"Search 503; waiting {delay}s before checking readback", flush=True)
                        await asyncio.sleep(delay)
                        latest = {d["id"] for d in missing_documents(docs, read_rows(cred))}
                        if doc["id"] not in latest:
                            break
            state["uploads"].append(doc["id"])
            write_state(STATE, state)
            print(f"verified upload {doc['id']}; attempts {len(state['attempts'])}/{LIMIT}", flush=True)
            await asyncio.sleep(12)
        remaining = missing_documents(docs, read_rows(cred))
        if remaining:
            raise RuntimeError(f"Readback incomplete: {len(remaining)} documents missing")
        verify_readback(docs, read_rows(cred))
        transport = AzureRestTransport(SEARCH, INDEX,
            lambda: cred.get_token("https://search.azure.com/.default").token)
        question = "How are account transactions linked to clients and loans?"
        base = dict(question=question, history=(), target="financial",
                    knowledge_version="i1-financial-v1", needs=(), max_items=5, token_budget=100000)
        for mode in ("lexical", "vector", "hybrid"):
            if mode in state["results"]:
                continue
            retriever = EvidenceSearchRetriever(transport, models, recorder,
                                                lambda s: len(encoding.encode(s)), mode=mode)
            result = await retriever.retrieve(RetrievalRequest(**base))
            if not result.items:
                raise RuntimeError(f"No {mode} results")
            state["results"][mode] = [{"id": x.knowledge_id, "score": x.score,
                "dependencies": len(x.relationships), "provenance": bool(x.provenance)}
                for x in result.items]
            write_state(STATE, state)
        for key, value in (("target", "invalid-target"), ("knowledge_version", "invalid-release")):
            retriever = EvidenceSearchRetriever(transport, models, recorder,
                                                lambda s: len(encoding.encode(s)), mode="lexical")
            if (await retriever.retrieve(RetrievalRequest(**{**base, key: value}))).items:
                raise RuntimeError(f"Filter failed: {key}")
        state["verified"] = {"readback": len(docs), "filters": True, "question": question}
        write_state(STATE, state)
        print(json.dumps({"verified": state["verified"], "results": state["results"],
                          "attempts": len(state["attempts"])}, indent=2), flush=True)
    finally:
        await client.close()
        await acred.close()
        cred.close()


if __name__ == "__main__":
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with STATE.with_suffix(".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another recovery runner holds the ledger lock") from None
        asyncio.run(main())
