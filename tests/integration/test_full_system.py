"""HTTP integration with real PostgreSQL and deterministic external transports."""
import json
import os
import time
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
import tiktoken
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.routes import api_router
from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile
from app.contracts.typed_values import decode_value
from app.engines.baseline.engine import BaselineEngine
from app.engines.proposed import ProposedEngine
from app.engines.proposed.models import IntentAssessment, Plan, Validation
from app.integrations.gremlin.adapter import GET_IN_EDGES, GET_OUT_EDGES, GET_VERTEX, CosmosTraversal
from app.integrations.search.adapter import EvidenceSearchRetriever
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.knowledge.documents.projection import project as documents
from app.knowledge.graph.projection import project
from app.knowledge.graph.retrieval import EvidenceGraphRetriever, GraphRetriever
from app.persistence.store import Store
from app.web.routes import web_router

URL = os.environ.get("W4_TEST_DATABASE_URL")
PORT = os.environ.get("W4_TEST_PORT")
pytestmark = pytest.mark.skipif(not URL or not PORT, reason="dedicated W4 PostgreSQL required")


class GraphTransport:
    def __init__(self, graph):
        self.nodes = {n["id"]: n for n in graph["vertices"]}
        self.edges = graph["edges"]

    async def submit(self, query, bindings):
        if query == GET_VERTEX:
            n = self.nodes.get(bindings["id"])
            if n is None:
                return []
            return [{"id": n["id"], "label": n["label"], "properties": {
                "partition": [{"value": bindings["p"]}], "payload": [{"value": json.dumps({
                    k: n[k] for k in ("target", "version", "properties")})}]}}]
        assert query in (GET_OUT_EDGES, GET_IN_EDGES)
        key = "source" if query == GET_OUT_EDGES else "target"
        edges = [e for e in self.edges if e[key] == bindings["id"] and e["label"] == bindings["label"]]
        return [{"id": e["id"], "label": e["label"], "outV": e["source"], "inV": e["target"],
                 "properties": {"payload": json.dumps(e["properties"])}} for e in edges[:bindings["n"]]]


class SearchTransport:
    async def search(self, body):
        doc = next(d for d in documents() if d["id"] == "K060")
        return {"value": [{**doc, "embedding_model": "text-embedding-3-small", "@search.score": 1.0}]}


class Model:
    async def invoke(self, request):
        return SimpleNamespace(content=json.dumps({"action": "answer", "sql": "SELECT sum(amount) FROM example", "message": None}))

    async def invoke_typed(self, request, output_type):
        payload = json.loads(request.content.splitlines()[-1])
        question = payload["question"]
        history = payload["history"]
        if output_type is IntentAssessment:
            if question == "failure":
                raise RuntimeError("fixture failure")
            result = IntentAssessment(decision="PROCEED", intent="total", knowledge_needs=("amount",), reason="clear")
        elif output_type is Plan:
            ids = {item["knowledge_id"] for item in payload["knowledge"]["items"]}
            assert {"K060", "K012", "K002"} <= ids
            if question == "typed":
                sql = "SELECT 12.30::numeric, DATE '2020-01-02', NULL, ARRAY[1,2]"
            elif question in ("correction", "quota"):
                sql = ("SELECT max(amount) FROM example" if history else "SELECT count(*) FROM example") if not payload.get("feedback") else "SELECT sum(amount) FROM example"
            else:
                sql = "SELECT sum(amount) FROM example"
            result = Plan(decision="PROCEED", sql=sql, reason="fixture")
        else:
            sql = payload["sql"]
            if question == "quota" and "sum" in sql and not history:
                verdict = "CLARIFY"
            elif question == "quota" or (question == "correction" and "count" in sql):
                verdict = "REVISE"
            elif question == "clarify" and not history:
                verdict = "CLARIFY"
            else:
                verdict = "ACCEPT"
            result = Validation(verdict=verdict, reason="Which transactions?" if verdict == "CLARIFY" else "fixture",
                                evidence="fixture", correction="Use sum" if verdict == "REVISE" else None,
                                missing_knowledge=())
        return result, None


def test_both_engines_http_and_durable_evidence():
    assert URL.rsplit("/", 1)[-1] == "w4_test"
    graph = project()
    traversal = CosmosTraversal(GraphTransport(graph), graph["target"], graph["version"])
    db = create_async_engine(URL)
    store = Store(db)
    schema = "CREATE TABLE example (amount integer);"
    encoding = tiktoken.get_encoding("cl100k_base")
    def count_tokens(value):
        return len(encoding.encode(value))
    executor = PostgresSqlExecutor(ExecutorConfig(target="financial", database="financial",
        conninfo=f"host=127.0.0.1 port={int(PORT)} dbname=financial user=wp07_reader"))
    def models(recorder, parent=None):
        return Model()
    def search(recorder):
        return EvidenceSearchRetriever(SearchTransport(), lambda _: None, recorder, count_tokens, mode="lexical")
    def graph_search(recorder):
        return EvidenceGraphRetriever(GraphRetriever(search(recorder), traversal, count_tokens), recorder)
    engines = {
        "baseline": BaselineEngine(store=store, model_factory=models, retriever_factory=search,
                                   executor=executor, schema_by_target={"financial": schema}),
        "proposed": ProposedEngine(store=store, model_factory=models, retriever_factory=graph_search,
                                   executor=executor, schema_by_target={"financial": schema}),
    }
    profile = ExecutionProfile(name="fixture", version="1", model="fixture", max_clarification_turns=2,
        max_correction_attempts=2, sql_timeout_seconds=3, processing_timeout_seconds=30,
        knowledge_version="i1-financial-v1", data_version="fixture", prompt_version="fixture")
    manager = RunManager(store, engines, {"fixture": profile})
    async def owner(x_owner: str = Header(default="owner")):
        return x_owner
    @asynccontextmanager
    async def lifespan(app):
        await manager.open()
        try:
            yield
        finally:
            await manager.close()
            await db.dispose()
    app = FastAPI(lifespan=lifespan)
    app.include_router(api_router(manager, owner))
    app.include_router(web_router(manager, owner, engines=list(engines), targets=["financial"], profiles=["fixture"]))
    with TestClient(app) as client:
        def poll(run_id):
            for _ in range(300):
                view = client.get(f"/api/runs/{run_id}").json()
                if view["status"] in ("COMPLETED", "WAITING", "FAILED", "completed", "waiting", "failed"):
                    return view
                time.sleep(.05)
            pytest.fail("run did not finish")
        def submit(engine, question):
            response = client.post("/api/runs", json={"engine": engine, "target": "financial", "profile": "fixture", "question": question})
            assert response.status_code == 202, response.text
            run_id = response.json()["run_id"]
            return run_id, poll(run_id)
        def resume(run_id):
            assert client.post(f"/api/runs/{run_id}/clarifications", json={"reply": "all"}).status_code == 202
            return poll(run_id)
        def result(run_id):
            return client.get(f"/api/runs/{run_id}/result").json()["result"]
        baseline_id, baseline = submit("baseline", "initial")
        assert baseline["status"].lower() == "completed"
        assert decode_value(result(baseline_id)["rows"][0][0]) == 5
        initial_id, initial = submit("proposed", "initial")
        assert initial["status"].lower() == "completed", initial
        assert decode_value(result(initial_id)["rows"][0][0]) == 5
        correction_id, correction = submit("proposed", "correction")
        assert correction["status"].lower() == "completed", correction
        evidence = client.get(f"/api/runs/{correction_id}/evidence").json()
        events = [e for span in evidence["spans"] for e in span["events"]]
        assert len([e for e in events if e["name"] == "validation"]) == 2
        graph_event = next(e for e in events if e["name"] == "graph_retrieval")
        assert {"K060", "K012", "K002"} <= set(graph_event["payload"]["selected_ids"])
        assert graph_event["payload"]["paths"]
        waiting_id, waiting = submit("proposed", "clarify")
        assert waiting["status"].lower() == "waiting"
        resumed = resume(waiting_id)
        assert resumed["status"].lower() == "completed", resumed
        quota_id, quota = submit("proposed", "quota")
        assert quota["status"].lower() == "waiting"
        exhausted = resume(quota_id)
        assert exhausted["status"].lower() == "failed"
        assert exhausted["outcome_reason"] == "failed_correction_exhausted"
        typed_id, typed = submit("proposed", "typed")
        assert typed["status"].lower() == "completed"
        data = result(typed_id)
        assert data["is_complete"] and [decode_value(x) for x in data["rows"][0]] == [Decimal("12.30"), date(2020, 1, 2), None, [1, 2]]
        failed_id, failed = submit("proposed", "failure")
        assert failed["status"].lower() == "failed"
        assert client.get(f"/api/runs/{failed_id}/result").status_code == 404
        for suffix in ("", "/result", "/evidence"):
            assert client.get(f"/api/runs/{initial_id}{suffix}", headers={"x-owner": "other"}).status_code == 404
        assert "proposed" in client.get("/").text.lower()
    with TestClient(app) as client:
        assert client.get(f"/api/runs/{correction_id}/result").status_code == 200
        saved = client.get(f"/api/runs/{correction_id}/evidence").json()
        assert any(span["operation"] == "graph_retrieval" for span in saved["spans"])


def test_application_factory_registers_both_engines(monkeypatch):
    from uuid import uuid4

    from app import main
    from app.contracts.models import EmbeddingResponse, Usage

    class FixtureModel(Model):
        async def embed(self, request):
            return EmbeddingResponse(vectors=(tuple([0.1] * 1536),), usage=Usage(
                invocation_id=uuid4(), run_id=request.run_id, span_id=uuid4(),
                model="fixture", deployment="fixture", status="ok"))

    class AsyncResource:
        async def close(self):
            pass

    class SyncResource:
        def get_token(self, scope):
            return SimpleNamespace(token="fixture")

        def close(self):
            pass

    class FixtureSearch(SearchTransport):
        def __init__(self, *args):
            pass

    monkeypatch.setenv("NL2DATA_APP_DATABASE_URL", URL)
    monkeypatch.setenv("NL2DATA_FINANCIAL_CONNINFO", f"host=127.0.0.1 port={int(PORT)} dbname=financial user=wp07_reader")
    monkeypatch.setenv("NL2DATA_SEARCH_MODE", "hybrid")
    monkeypatch.setenv("NL2DATA_GRAPH_MODE", "fixture")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://fixture.invalid")
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://fixture.invalid")
    monkeypatch.setenv("AZURE_SEARCH_INDEX", "fixture")
    monkeypatch.setattr(main, "AzureCliCredential", AsyncResource)
    monkeypatch.setattr(main, "SyncAzureCliCredential", SyncResource)
    monkeypatch.setattr(main, "azure_client", lambda *_: AsyncResource())
    monkeypatch.setattr(main, "AzureRestTransport", FixtureSearch)
    monkeypatch.setattr(main, "AzureModels", lambda *args, **kwargs: FixtureModel())
    app = main.create_app()
    with TestClient(app) as client:
        page = client.get("/").text
        assert "baseline" in page and "proposed" in page and "local-graph-fixture" in page
        for engine in ("baseline", "proposed"):
            response = client.post("/api/runs", json={"engine": engine, "target": "financial",
                "profile": "local-graph-fixture", "question": "initial"})
            assert response.status_code == 202
            run_id = response.json()["run_id"]
            for _ in range(300):
                view = client.get(f"/api/runs/{run_id}").json()
                if view["status"].lower() in ("completed", "failed"):
                    break
                time.sleep(.05)
            assert view["status"].lower() == "completed", view
            assert client.get(f"/api/runs/{run_id}/result").status_code == 200
