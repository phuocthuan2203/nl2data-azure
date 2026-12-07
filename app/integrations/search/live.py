"""One-shot, bounded ingestion and live verification for the Financial release."""

import asyncio
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from azure.identity import AzureCliCredential
from azure.identity.aio import AzureCliCredential as AsyncAzureCliCredential

from app.contracts.models import RetrievalRequest
from app.integrations.llm.adapter import AzureModels, azure_client
from app.integrations.search.adapter import EvidenceSearchRetriever
from app.integrations.search.index import embed_documents, index_schema, upload_payload, verify_readback, verify_upload
from app.integrations.search.transport import AzureRestTransport
from app.knowledge.documents.projection import project
from app.observability.recorder import EvidenceRecorder

INDEX = "nl2data-financial-v1"
SEARCH = "https://azure-experiment-search.search.windows.net"
OPENAI = "https://azure-experiment-ai.cognitiveservices.azure.com"
VERSION = "2025-09-01"
EVIDENCE = Path("/tmp/wp04-live-evidence.jsonl")


class Evidence:
    async def save_span(self, span):
        if span.status != "running":
            with EVIDENCE.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"span": span.model_dump(mode="json")}) + "\n")

    async def save_usage(self, usage):
        with EVIDENCE.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"usage": usage.model_dump(mode="json")}) + "\n")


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


async def main():
    docs = project()
    try:
        with EVIDENCE.open("x", encoding="utf-8") as out:
            out.write(json.dumps({"budget": 200, "planned_max_items": len(docs) + 2}) + "\n")
    except FileExistsError:
        raise RuntimeError("Evidence ledger exists; inspect previous usage before another run") from None
    cred = AzureCliCredential()
    stats = request(cred, "GET", "/servicestats")
    counts = stats["counters"]["indexesCount"]
    if counts["usage"] >= counts["quota"]:
        raise RuntimeError("No free index slot")
    try:
        request(cred, "GET", "/indexes/" + INDEX)
    except RuntimeError as exc:
        if str(exc) != "Search HTTP 404":
            raise
    else:
        raise RuntimeError("Index already exists; inspect identity and schema manually")
    # POST creates only and fails on collision; never replaces an existing index.
    request(cred, "POST", "/indexes", index_schema(INDEX))
    acred = AsyncAzureCliCredential()
    client = azure_client(OPENAI, acred, timeout=120)
    run_id = uuid4()
    recorder = EvidenceRecorder(Evidence(), run_id)
    models = AzureModels(client, recorder, max_attempts=1, timeout=120,
                         implementation_version="284b2b5")
    try:
        with EVIDENCE.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"attempted_embedding_items": len(docs)}) + "\n")
        vectors, usage = await embed_documents(docs, models, run_id)
        upload = request(cred, "POST", f"/indexes/{INDEX}/docs/index", upload_payload(docs, vectors))
        verify_upload(upload, {d["id"] for d in docs})
        rows = request(cred, "POST", f"/indexes/{INDEX}/docs/search", {
            "search": "*", "top": 1000,
            "select": "id,target,knowledge_version,embedding_model,content,classification,dependency_ids,provenance"})
        if "@odata.nextLink" in rows or "@search.nextPageParameters" in rows:
            raise RuntimeError("Readback requires pagination")
        verify_readback(docs, rows["value"])
        transport = AzureRestTransport(SEARCH, INDEX,
            lambda: cred.get_token("https://search.azure.com/.default").token)
        question = "How are account transactions linked to clients and loans?"
        base = dict(question=question, history=(), target="financial",
                    knowledge_version="i1-financial-v1", needs=(), max_items=5, token_budget=100000)
        results = {}
        for mode in ("lexical", "vector", "hybrid"):
            retriever = EvidenceSearchRetriever(transport,
                lambda span: AzureModels(client, recorder, max_attempts=1, timeout=120,
                    parent_span_id=span, implementation_version="284b2b5"), recorder,
                lambda s: len(s.encode("utf-8")), mode=mode)
            result = await retriever.retrieve(RetrievalRequest(**base))
            results[mode] = [{"id": x.knowledge_id, "score": x.score,
                              "dependencies": len(x.relationships),
                              "provenance": bool(x.provenance)} for x in result.items]
            if not result.items:
                raise RuntimeError(f"No {mode} results")
        for key, value in (("target", "invalid-target"), ("knowledge_version", "invalid-release")):
            retriever = EvidenceSearchRetriever(transport, lambda _: models, recorder,
                                                lambda s: len(s), mode="lexical")
            if (await retriever.retrieve(RetrievalRequest(**{**base, key: value}))).items:
                raise RuntimeError(f"Filter failed: {key}")
        summary = {"index": INDEX, "documents": len(docs), "readback": "exact",
                   "ingestion_input_tokens": usage.input_tokens, "question": question,
                   "results": results, "negative_target_and_release": "passed",
                   "run_id": str(run_id)}
        print(json.dumps(summary, indent=2))
    finally:
        await client.close()
        await acred.close()
        cred.close()


if __name__ == "__main__":
    asyncio.run(main())
