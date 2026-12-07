"""Read-only synthetic Search-to-Gremlin integration smoke check."""

import os
from contextlib import asynccontextmanager
from uuid import uuid4

from app.contracts.models import EmbeddingResponse, RetrievalRequest, Usage
from app.integrations.llm import azure_client
from app.integrations.search.adapter import AzureSearchRetriever
from app.integrations.search.transport import AzureRestTransport
from app.knowledge.graph.retrieval import GraphRetriever


@asynccontextmanager
async def azure_search():
    """Build a hybrid Search retriever using the caller's Azure CLI identity."""
    import tiktoken
    from azure.identity import AzureCliCredential as SyncCredential
    from azure.identity.aio import AzureCliCredential

    run_id = uuid4()
    sync_credential, credential = SyncCredential(), AzureCliCredential()
    client = None
    try:
        transport = AzureRestTransport(
            os.environ["AZURE_SEARCH_ENDPOINT"], os.environ["AZURE_SEARCH_INDEX"],
            lambda: sync_credential.get_token("https://search.azure.com/.default").token,
        )
        client = azure_client(os.environ["AZURE_OPENAI_ENDPOINT"], credential)
        deployment = os.environ.get("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small")

        class Embedder:
            async def embed(self, request):
                try:
                    response = await client.embeddings.create(
                        model=deployment, input=list(request.texts), dimensions=1536
                    )
                    data = sorted(response.data, key=lambda item: item.index)
                    if [item.index for item in data] != list(range(len(request.texts))):
                        raise ValueError("Unexpected embedding indices")
                    usage = Usage(invocation_id=uuid4(), run_id=run_id, span_id=uuid4(),
                                  model=request.model_version, deployment=deployment, status="success",
                                  input_tokens=getattr(response.usage, "prompt_tokens", None))
                    return EmbeddingResponse(vectors=tuple(tuple(item.embedding) for item in data),
                                             usage=usage)
                except Exception:
                    raise RuntimeError("Synthetic embedding request failed") from None

        encoding = tiktoken.encoding_for_model("gpt-4.1-mini")
        count_tokens = lambda value: len(encoding.encode(value))  # noqa: E731
        yield AzureSearchRetriever(transport, Embedder(), run_id, count_tokens), count_tokens
    finally:
        if client is not None:
            await client.close()
        await credential.close()
        sync_credential.close()


async def verify_search_graph(search, traversal, count_tokens):
    """Report observed seeds and graph paths without asserting relevance quality."""
    request = RetrievalRequest(
        question="How are outgoing transactions identified?", history=(),
        target="financial", knowledge_version="i1-financial-v1",
        needs=("outgoing transaction direction",), max_items=12, token_budget=6000,
    )
    result = await GraphRetriever(search, traversal, count_tokens).retrieve_detailed(request)
    selected = {item.knowledge_id for item in result.result.items}
    seeds = [item for group in result.seed_evidence for item in group["selected_seeds"]]
    if not seeds or not selected.intersection(seeds):
        raise ValueError("Search did not yield a graph-resolved seed")
    dependency_paths = [path for path in result.paths if any(
        step["relation"] == "DEPENDS_ON" for step in path["path"]
    )]
    return {
        "target": result.target, "version": result.version,
        "seed_evidence": list(result.seed_evidence),
        "selected_ids": sorted(selected), "dependency_paths": dependency_paths,
        "limits": list(result.result.limits_reached), "context_tokens": result.tokens,
    }
