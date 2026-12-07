"""Single-process local runtime with explicitly selected knowledge mode."""

import os
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path

import tiktoken
from azure.identity import AzureCliCredential as SyncAzureCliCredential
from azure.identity.aio import AzureCliCredential
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.routes import api_router
from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile, RetrievalResult
from app.engines.baseline.engine import BaselineEngine
from app.engines.proposed import ProposedEngine
from app.integrations.llm import AzureModels, azure_client
from app.integrations.search.adapter import EvidenceSearchRetriever
from app.integrations.search.transport import AzureRestTransport
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.knowledge.graph.projection import project
from app.knowledge.graph.retrieval import EvidenceGraphRetriever, GraphRetriever
from app.knowledge.graph.store import MemoryGraph
from app.persistence.store import Store
from app.web.routes import web_router


class SchemaOnlyRetriever:
    """Explicit development mode; no claims of business knowledge retrieval."""

    async def retrieve(self, request):
        return RetrievalResult(items=(), limits_reached=("schema_only",))


def create_app():
    mode = os.environ.get("NL2DATA_SEARCH_MODE", "hybrid")
    if mode not in ("hybrid", "schema-only"):
        raise ValueError("NL2DATA_SEARCH_MODE must be hybrid or schema-only")
    graph_mode = os.environ.get("NL2DATA_GRAPH_MODE", "disabled")
    if graph_mode not in ("disabled", "fixture"):
        raise ValueError("NL2DATA_GRAPH_MODE must be disabled or fixture")
    if graph_mode == "fixture" and mode != "hybrid":
        raise ValueError("Graph fixture mode requires hybrid Search")
    db = create_async_engine(os.environ["NL2DATA_APP_DATABASE_URL"])
    store = Store(db)
    credential = AzureCliCredential()
    client = azure_client(os.environ["AZURE_OPENAI_ENDPOINT"], credential)
    sync_credential = SyncAzureCliCredential() if mode == "hybrid" else None
    transport = None
    if sync_credential:
        transport = AzureRestTransport(
            os.environ["AZURE_SEARCH_ENDPOINT"], os.environ["AZURE_SEARCH_INDEX"],
            lambda: sync_credential.get_token("https://search.azure.com/.default").token,
        )
    encoding = tiktoken.encoding_for_model("gpt-4.1-mini")

    def models(recorder, parent_span_id=None):
        return AzureModels(client, recorder, max_attempts=1, parent_span_id=parent_span_id)

    def retrieval(recorder):
        if mode == "schema-only":
            return SchemaOnlyRetriever()
        return EvidenceSearchRetriever(transport, lambda span: models(recorder, span), recorder,
                                       lambda value: len(encoding.encode(value)))

    schema = Path("data/financial/schema/schema.sql").read_text(encoding="utf-8")
    executor = PostgresSqlExecutor(ExecutorConfig(target="financial", conninfo=os.environ["NL2DATA_FINANCIAL_CONNINFO"]))
    baseline = BaselineEngine(store=store, model_factory=models, retriever_factory=retrieval,
                              executor=executor, schema_by_target={"financial": schema})
    engines = {"baseline": baseline}
    profile_name = "interactive"
    prompt_version = baseline.prompt.version
    if graph_mode == "fixture":
        graph = MemoryGraph(project())

        def graph_retrieval(recorder):
            retriever = GraphRetriever(retrieval(recorder), graph,
                                       lambda value: len(encoding.encode(value)))
            return EvidenceGraphRetriever(retriever, recorder)

        engines["proposed"] = ProposedEngine(store=store, model_factory=models,
            retriever_factory=graph_retrieval, executor=executor,
            schema_by_target={"financial": schema})
        profile_name = "local-graph-fixture"
        prompt_versions = [baseline.prompt.version]
        for name in ("interpreter", "planner", "validator"):
            prompt_versions.append(sha256(Path(f"prompts/proposed/{name}.txt").read_bytes()).hexdigest())
        prompt_version = sha256("\n".join(prompt_versions).encode()).hexdigest()
    profile = ExecutionProfile(name=profile_name, version="1", model="gpt-4.1-mini",
        max_clarification_turns=3, max_correction_attempts=2 if graph_mode == "fixture" else 0, sql_timeout_seconds=20,
        processing_timeout_seconds=60, knowledge_version="i1-financial-v1",
        data_version="bird_minidev_financial", prompt_version=prompt_version)
    manager = RunManager(store, engines, {profile_name: profile})

    async def local_owner():
        return "local-development"

    @asynccontextmanager
    async def lifespan(app):
        try:
            await manager.open()
            yield
        finally:
            await manager.close()
            await db.dispose()
            await client.close()
            await credential.close()
            if sync_credential:
                sync_credential.close()

    app = FastAPI(lifespan=lifespan)
    app.include_router(api_router(manager, local_owner))
    app.include_router(web_router(manager, local_owner, engines=list(engines),
                                  targets=["financial"], profiles=[profile_name]))
    return app
