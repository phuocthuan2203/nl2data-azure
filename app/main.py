"""Single-process local runtime with explicitly selected knowledge mode."""

import asyncio
import os
import importlib
from contextlib import asynccontextmanager
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import tiktoken
from azure.identity import AzureCliCredential as SyncAzureCliCredential
from azure.identity import ManagedIdentityCredential as SyncManagedIdentityCredential
from azure.identity.aio import AzureCliCredential, ManagedIdentityCredential
from fastapi import FastAPI, HTTPException
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.routes import api_router
from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile, RetrievalResult, RuntimeConfiguration
from app.engines.baseline.engine import BaselineEngine
from app.engines.proposed import ProposedEngine
from app.integrations.llm import AzureModels, azure_client
from app.integrations.gremlin.adapter import CosmosTraversal, DriverTransport
from app.integrations.search.adapter import API_VERSION, EvidenceSearchRetriever, SearchConfig
from app.integrations.search.transport import SEARCH_MAX_ATTEMPTS, SEARCH_TRANSPORT_CONCURRENCY, AzureRestTransport
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.knowledge.graph.projection import project
from app.knowledge.graph.retrieval import SEARCH_CONCURRENCY, EvidenceGraphRetriever, GraphRetriever, RetrievalConfig
from app.knowledge.graph.store import MemoryGraph
from app.persistence.store import Store
from app.web.routes import web_router

APP_DATABASE_POOL_TIMEOUT = 5
APP_DATABASE_CONNECT_ARGS = {
    "connect_timeout": 5,
    "options": "-c lock_timeout=3000 -c statement_timeout=10000 "
               "-c idle_in_transaction_session_timeout=15000",
}


class SchemaOnlyRetriever:
    """Explicit development mode; no claims of business knowledge retrieval."""

    async def retrieve(self, request):
        return RetrievalResult(items=(), limits_reached=("schema_only",))


def source_fingerprint():
    paths = sorted([*Path("app").rglob("*.py"), *Path("app/web/templates").rglob("*.html"),
                    *Path("prompts").rglob("*.txt"), *Path("migrations").rglob("*.py"),
                    Path("pyproject.toml"), Path("uv.lock")])
    digest = sha256()
    for path in paths:
        digest.update(str(path).encode() + b"\0" + sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def create_app(*, product_ui_router=None):
    runtime_mode = os.environ.get("NL2DATA_RUNTIME_MODE", "research")
    if runtime_mode not in ("research", "product"):
        raise ValueError("NL2DATA_RUNTIME_MODE must be research or product")
    if runtime_mode != "product" and product_ui_router is not None:
        raise ValueError("Product UI router requires product runtime")
    boundary = os.environ.get("NL2DATA_PRODUCT_IDENTITY_BOUNDARY", "")
    if runtime_mode == "product" and boundary != "easy-auth-private-ingress":
        raise ValueError("Product requires a verified Easy Auth ingress boundary")
    product_origin = os.environ.get("NL2DATA_PRODUCT_ORIGIN", "")
    if runtime_mode == "product":
        from app.product.request_protection import origin_of
        origin = origin_of(product_origin, origin_header=True)
        if origin is None or origin[0] != "https":
            raise ValueError("Product requires an HTTPS product origin")
    mode = os.environ.get("NL2DATA_SEARCH_MODE", "hybrid")
    if mode not in ("hybrid", "schema-only"):
        raise ValueError("NL2DATA_SEARCH_MODE must be hybrid or schema-only")
    graph_mode = os.environ.get("NL2DATA_GRAPH_MODE", "disabled")
    if graph_mode not in ("disabled", "fixture", "cosmos"):
        raise ValueError("NL2DATA_GRAPH_MODE must be disabled, fixture or cosmos")
    if runtime_mode == "product" and (mode != "hybrid" or graph_mode != "cosmos"):
        raise ValueError("Product requires hybrid Search and Cosmos graph")
    if graph_mode != "disabled" and mode != "hybrid":
        raise ValueError("Graph mode requires hybrid Search")
    graph_client = None
    factory = None
    if graph_mode == "cosmos":
        factory_path = os.environ.get("NL2DATA_GREMLIN_CLIENT_FACTORY", "")
        module, separator, name = factory_path.partition(":")
        if not separator or not all(part.isidentifier() for part in module.split(".")) or not name.isidentifier():
            raise ValueError("NL2DATA_GREMLIN_CLIENT_FACTORY must be module:function")
        factory = getattr(importlib.import_module(module), name)
        if not callable(factory):
            raise ValueError("Gremlin client factory must be callable")
    if runtime_mode == "product":
        from app.product.postgres_identity import validate_product_database_config
        validate_product_database_config(os.environ["NL2DATA_APP_DATABASE_URL"],
                                         os.environ["NL2DATA_FINANCIAL_CONNINFO"])
    db = create_async_engine(
        os.environ["NL2DATA_APP_DATABASE_URL"], pool_timeout=APP_DATABASE_POOL_TIMEOUT,
        connect_args=APP_DATABASE_CONNECT_ARGS,
    )
    store = Store(db)
    managed_client_id = os.environ.get("AZURE_CLIENT_ID")
    if runtime_mode == "product" and not managed_client_id:
        raise ValueError("Product requires a managed identity client ID")
    financial_client_id = os.environ.get("NL2DATA_FINANCIAL_AZURE_CLIENT_ID")
    if runtime_mode == "product" and not financial_client_id:
        raise ValueError("Product requires a separate Financial managed identity client ID")
    credential = (ManagedIdentityCredential(client_id=managed_client_id)
                  if runtime_mode == "product" else AzureCliCredential())
    financial_credential = (ManagedIdentityCredential(client_id=financial_client_id)
                            if runtime_mode == "product" else None)
    client = azure_client(os.environ["AZURE_OPENAI_ENDPOINT"], credential)
    sync_credential = (SyncManagedIdentityCredential(client_id=managed_client_id)
                       if runtime_mode == "product" else
                       SyncAzureCliCredential() if mode == "hybrid" else None)
    if runtime_mode == "product":
        from app.product.postgres_identity import configure_postgres_identity
        configure_postgres_identity(db, sync_credential)
    transport = None
    if mode == "hybrid":
        transport = AzureRestTransport(
            os.environ["AZURE_SEARCH_ENDPOINT"], os.environ["AZURE_SEARCH_INDEX"],
            lambda: sync_credential.get_token("https://search.azure.com/.default").token,
        )
    encoding = tiktoken.encoding_for_model("gpt-4.1-mini")
    search_config = SearchConfig()
    graph_config = RetrievalConfig()
    source_version = source_fingerprint()

    def models(recorder, parent_span_id=None):
        if runtime_mode == "product":
            from app.product.evidence.model import ProductEvidenceModels
            model_class = ProductEvidenceModels
        else:
            model_class = AzureModels
        return model_class(client, recorder, max_attempts=2, timeout=30,
                           implementation_version=source_version, parent_span_id=parent_span_id,
                           record_response_model=runtime_mode == "product")

    def retrieval(recorder):
        if mode == "schema-only":
            return SchemaOnlyRetriever()
        return EvidenceSearchRetriever(transport, lambda span: models(recorder, span), recorder,
                                       lambda value: len(encoding.encode(value)), search_config,
                                       implementation_version=source_version)

    schema_path = ("tools/financial/public/schema.sql" if runtime_mode == "product"
                   else "data/financial/schema/schema.sql")
    schema = Path(schema_path).read_text(encoding="utf-8")
    executor_config = ExecutorConfig(target="financial", conninfo=os.environ["NL2DATA_FINANCIAL_CONNINFO"],
                                     public_financial_only=runtime_mode == "product")
    executor = PostgresSqlExecutor(executor_config, credential=financial_credential)
    if runtime_mode == "product":
        from app.product.financial_guard import PublicFinancialExecutor
        executor = PublicFinancialExecutor(executor)
    baseline = BaselineEngine(store=store, model_factory=models, retriever_factory=retrieval,
                              executor=executor, schema_by_target={"financial": schema})
    engines = {"baseline": baseline}
    graph = None
    profile_name = "interactive"
    prompt_version = baseline.prompt.version
    if graph_mode != "disabled":
        graph_search_slots = asyncio.Semaphore(SEARCH_CONCURRENCY)
        if graph_mode == "fixture":
            graph = MemoryGraph(project())

        def graph_retrieval(recorder):
            retriever = GraphRetriever(retrieval(recorder), graph,
                                       lambda value: len(encoding.encode(value)), graph_config,
                                       search_slots=graph_search_slots)
            return EvidenceGraphRetriever(retriever, recorder)

        engines["proposed"] = ProposedEngine(store=store, model_factory=models,
            retriever_factory=graph_retrieval, executor=executor,
            schema_by_target={"financial": schema})
        profile_name = "local-graph-fixture" if graph_mode == "fixture" else "owner-live"
        prompt_versions = [baseline.prompt.version]
        for name in ("interpreter", "planner", "validator"):
            prompt_versions.append(sha256(Path(f"prompts/proposed/{name}.txt").read_bytes()).hexdigest())
        prompt_version = sha256("\n".join(prompt_versions).encode()).hexdigest()
    runtime = RuntimeConfiguration(source_sha256=source_version,
        schema_sha256=sha256(schema.encode()).hexdigest(), search_mode=mode, graph_mode=graph_mode,
        gremlin_client_version=version("gremlinpython") if graph_mode == "cosmos" else None,
        gremlin_factory=factory_path if graph_mode == "cosmos" else None,
        search_index=os.environ["AZURE_SEARCH_INDEX"] if mode == "hybrid" else None,
        search_api_version=API_VERSION if mode == "hybrid" else None,
        chat_deployment="gpt-4.1-mini", embedding_deployment="text-embedding-3-small" if mode == "hybrid" else None,
        model_max_attempts=2, model_timeout_seconds=30,
        search={**asdict(search_config), "transport_max_attempts": SEARCH_MAX_ATTEMPTS,
                "transport_concurrency": SEARCH_TRANSPORT_CONCURRENCY,
                "transport_timeout_seconds": transport.timeout_seconds} if mode == "hybrid" else {},
        graph={**asdict(graph_config), "search_concurrency": SEARCH_CONCURRENCY} if graph_mode != "disabled" else {},
        sql={"max_rows": executor_config.max_rows, "max_bytes": executor_config.max_bytes,
             "max_timeout_seconds": executor_config.max_timeout_seconds},
        retrieval={"baseline_max_items": 10, "proposed_max_items": 20, "token_budget": 4000})
    profile = ExecutionProfile(name=profile_name, version="1", model="gpt-4.1-mini",
        max_clarification_turns=3, max_correction_attempts=2 if graph_mode != "disabled" else 0, sql_timeout_seconds=20,
        processing_timeout_seconds=60, knowledge_version="i1-financial-v1",
        data_version="bird_minidev_financial", prompt_version=prompt_version, runtime=runtime)
    evaluation = profile.model_copy(update={"name": "evaluation", "version": "2",
                                             "max_clarification_turns": 1,
                                             "max_correction_attempts": 2,
                                             "processing_timeout_seconds": 120})
    profiles = {profile.name: profile, evaluation.name: evaluation}
    manager = RunManager(store, engines, profiles)

    async def local_owner():
        return "local-development"

    @asynccontextmanager
    async def lifespan(app):
        nonlocal graph, graph_client
        try:
            if graph_mode == "cosmos":
                graph_client = factory()
                if not callable(getattr(graph_client, "submit", None)) or not callable(getattr(graph_client, "close", None)):
                    raise ValueError("Gremlin factory must return a client with submit and close")
                graph = CosmosTraversal(DriverTransport(graph_client), "financial", "i1-financial-v1")
            await manager.open()
            yield
        finally:
            await manager.close()
            await db.dispose()
            await client.close()
            await credential.close()
            if financial_credential:
                await financial_credential.close()
            if sync_credential:
                sync_credential.close()
            if graph_client and callable(getattr(graph_client, "close", None)):
                await asyncio.to_thread(graph_client.close)

    app = FastAPI(lifespan=lifespan)
    if runtime_mode == "product":
        @app.get("/healthz", include_in_schema=False)
        async def health():
            if not manager.is_ready():
                raise HTTPException(503, "Run service unavailable")
            return {"status": "ready"}


        from app.product.ui.routes import router as default_product_ui
        from app.product.composition import configure_product

        configure_product(app, manager, db, browser_origin=product_origin,
                          easy_auth_boundary_verified=True, ui_router=product_ui_router or default_product_ui)
    else:
        app.include_router(api_router(manager, local_owner))
        app.include_router(web_router(manager, local_owner, engines=list(engines),
                                      targets=["financial"], profiles=list(profiles)))
    return app
