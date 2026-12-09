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
from app.engines.proposed.models import DIMENSIONS, IntentAssessment, Plan, Validation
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
FINANCIAL_CONNINFO = os.environ.get("W4_TEST_FINANCIAL_CONNINFO")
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
            result = Plan(decision="PROCEED", sql=sql, reason="fixture", requirements=("total amount",))
        else:
            ids = {item["knowledge_id"] for item in payload["knowledge"]["items"]}
            assert {"K060", "K012", "K002"} <= ids
            sql = payload["sql"]
            if question == "quota" and "sum" in sql and not history:
                verdict = "CLARIFY"
            elif question == "quota" or (question == "correction" and "count" in sql):
                verdict = "REVISE"
            elif question == "clarify" and not history:
                verdict = "CLARIFY"
            else:
                verdict = "ACCEPT"
            result = Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict=verdict, reason="Which transactions?" if verdict == "CLARIFY" else "fixture",
                                evidence="fixture", correction="Use sum" if verdict == "REVISE" else None,
                                missing_knowledge=(), requirements=({"requirement": "total amount",
                    "status": "UNMET" if verdict == "REVISE" else "SUPPORTED", "evidence": "fixture"},))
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
        conninfo=FINANCIAL_CONNINFO or f"host=127.0.0.1 port={int(PORT)} dbname=financial user=wp07_reader"))
    def models(recorder, parent=None):
        from app.integrations.llm import AzureModels

        class RecordedFixtureModel:
            def __init__(self):
                async def create(**body):
                    schema = body["response_format"]["json_schema"]["schema"]
                    output_type = {"IntentAssessment": IntentAssessment, "Plan": Plan,
                                   "Validation": Validation}[schema["title"]]
                    output, _ = await Model().invoke_typed(
                        SimpleNamespace(content=body["messages"][0]["content"]), output_type)
                    return SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(
                            refusal=None, content=output.model_dump_json()), finish_reason="stop")],
                        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2),
                        _request_id="synthetic")

                client = SimpleNamespace(chat=SimpleNamespace(
                    completions=SimpleNamespace(create=create)))
                self.recorded = AzureModels(client, recorder, max_attempts=1,
                                            parent_span_id=parent)

            async def invoke(self, request):
                return await Model().invoke(request)

            async def invoke_typed(self, request, output_type):
                return await self.recorded.invoke_typed(request, output_type)

        return RecordedFixtureModel()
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
    evaluation = profile.model_copy(update={"name": "evaluation", "max_clarification_turns": 1})
    manager = RunManager(store, engines, {"fixture": profile, "evaluation": evaluation})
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
        def submit(engine, question, profile_name="fixture"):
            response = client.post("/api/runs", json={"engine": engine, "target": "financial", "profile": profile_name, "question": question})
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
        baseline_evidence = client.get(f"/api/runs/{baseline_id}/evidence").json()
        assert baseline_evidence["engine"] == "baseline"
        sql_span = next(s for s in baseline_evidence["spans"] if s["operation"] == "sql.execute")
        assert sql_span["started_at"] and sql_span["ended_at"]
        assert sql_span["events"][0]["payload"]["status"] == "SUCCESS"
        assert baseline_evidence["selected_sql"] == "SELECT sum(amount) FROM example"
        assert baseline_evidence["selected_result_id"] == baseline_evidence["delivered_result_id"]
        baseline_events = [e for span in baseline_evidence["spans"] for e in span["events"]]
        knowledge = next(e["payload"] for e in baseline_events if e["name"] == "knowledge")
        assert knowledge["queries"] and knowledge["items"][0]["score"] == 1.0
        assert knowledge["items"][0]["provenance"]
        initial_id, initial = submit("proposed", "initial")
        assert initial["status"].lower() == "completed", initial
        assert decode_value(result(initial_id)["rows"][0][0]) == 5
        correction_id, correction = submit("proposed", "correction")
        assert correction["status"].lower() == "completed", correction
        evidence = client.get(f"/api/runs/{correction_id}/evidence").json()
        model_spans = [s for s in evidence["spans"] if s["operation"] == "model.invoke"]
        assert [s["attributes"]["prompt_id"] for s in model_spans].count("planner") == 2
        assert [s["attributes"]["prompt_id"] for s in model_spans].count("validator") == 2
        assert len(evidence["usage"]) == evidence["usage_summary"]["chat_attempts"] == 5
        assert evidence["usage_summary"]["chat_invocations"] == 5
        assert evidence["profile"]["knowledge_version"] == "i1-financial-v1"
        sql_spans = [s for s in evidence["spans"] if s["operation"] == "sql.execute"]
        assert len(sql_spans) == 2
        assert all(s["started_at"] and s["ended_at"] for s in sql_spans)
        assert all(s["events"][0]["payload"]["status"] == "SUCCESS" for s in sql_spans)
        assert evidence["selected_candidate_id"] and evidence["selected_sql"] == "SELECT sum(amount) FROM example"
        assert evidence["selected_result_id"] == evidence["delivered_result_id"]
        assert evidence["delivered_result_id"] == client.get(f"/api/runs/{correction_id}/result").json()["result_id"]
        assert evidence["elapsed_seconds"] >= 0
        events = [e for span in evidence["spans"] for e in span["events"]]
        assert len([e for e in events if e["name"] == "validation"]) == 2
        assert [e["payload"]["assessment"]["verdict"] for e in events if e["name"] == "validation"] == ["REVISE", "ACCEPT"]
        assert all(set(e["payload"]["assessment"]) == {"verdict"} for e in events if e["name"] == "validation")
        page = client.get(f"/runs/{correction_id}/evidence").text
        assert "SELECT sum(amount) FROM example" in page and "K060" in page
        assert "REVISE" in page and "ACCEPT" in page and "correction" in page
        graph_event = next(e for e in events if e["name"] == "graph_retrieval")
        assert {"K060", "K012", "K002"} <= set(graph_event["payload"]["selected_ids"])
        assert graph_event["payload"]["paths"]
        waiting_id, waiting = submit("proposed", "clarify")
        assert waiting["status"].lower() == "waiting"
        resumed = resume(waiting_id)
        assert resumed["status"].lower() == "completed", resumed
        quota_id, quota = submit("proposed", "quota", "evaluation")
        assert quota["status"].lower() == "waiting"
        exhausted = resume(quota_id)
        assert exhausted["status"].lower() == "failed"
        assert exhausted["outcome_reason"] == "failed_correction_exhausted"
        quota_evidence = client.get(f"/api/runs/{quota_id}/evidence").json()
        assert quota_evidence["profile"]["max_correction_attempts"] == 2
        quota_events = [e for span in quota_evidence["spans"] for e in span["events"]]
        corrections = sorted((e for e in quota_events if e["name"] == "correction"),
                             key=lambda event: event["occurred_at"])
        assert [e["payload"]["attempt"] for e in corrections] == [1, 2]
        typed_id, typed = submit("proposed", "typed")
        assert typed["status"].lower() == "completed"
        data = result(typed_id)
        assert data["is_complete"] and [decode_value(x) for x in data["rows"][0]] == [Decimal("12.30"), date(2020, 1, 2), None, [1, 2]]
        failed_id, failed = submit("proposed", "failure")
        assert failed["status"].lower() == "failed"
        failed_evidence = client.get(f"/api/runs/{failed_id}/evidence").json()
        assert failed_evidence["selected_sql"] is None and failed_evidence["delivered_result_id"] is None
        assert client.get(f"/api/runs/{failed_id}/result").status_code == 404
        for suffix in ("", "/result", "/evidence"):
            assert client.get(f"/api/runs/{initial_id}{suffix}", headers={"x-owner": "other"}).status_code == 404
        assert "proposed" in client.get("/").text.lower()
    with TestClient(app) as client:
        assert client.get(f"/api/runs/{correction_id}/result").status_code == 200
        saved = client.get(f"/api/runs/{correction_id}/evidence").json()
        assert any(span["operation"] == "graph_retrieval" for span in saved["spans"])


@pytest.mark.parametrize("graph_mode", ["fixture", "cosmos"])
def test_application_factory_registers_both_engines(monkeypatch, graph_mode):
    import asyncio
    import sys
    from uuid import uuid4

    from app import main
    from app.contracts.models import EmbeddingResponse, Usage

    class FixtureModel(Model):
        async def invoke(self, request):
            if '"original_question": "repeat_clarify"' in request.content:
                return SimpleNamespace(content=json.dumps({"action": "clarify", "sql": None,
                                                           "message": "Which?"}))
            return await super().invoke(request)

        async def invoke_typed(self, request, output_type):
            payload = json.loads(request.content.splitlines()[-1])
            if output_type is IntentAssessment and payload["question"] == "repeat_clarify":
                return IntentAssessment(decision="CLARIFY", intent="fixture", knowledge_needs=(),
                                        reason="Which?"), None
            return await super().invoke_typed(request, output_type)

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
            self.timeout_seconds = 30

    class FixtureGremlinClient:
        def __init__(self):
            self.transport = GraphTransport(project())
            self.closed = False
            self.fail = False

        def submit(self, query, bindings):
            if self.fail:
                raise ConnectionError("fixture graph failure")
            rows = asyncio.run(self.transport.submit(query, bindings))
            return SimpleNamespace(all=lambda: SimpleNamespace(result=lambda: rows))

        def close(self):
            self.closed = True

    graph_client = FixtureGremlinClient()
    monkeypatch.setitem(sys.modules, "fixture_gremlin_factory", SimpleNamespace(create=lambda: graph_client))

    monkeypatch.setenv("NL2DATA_APP_DATABASE_URL", URL)
    monkeypatch.setenv("NL2DATA_FINANCIAL_CONNINFO", FINANCIAL_CONNINFO or f"host=127.0.0.1 port={int(PORT)} dbname=financial user=wp07_reader")
    monkeypatch.setenv("NL2DATA_SEARCH_MODE", "hybrid")
    monkeypatch.setenv("NL2DATA_GRAPH_MODE", graph_mode)
    monkeypatch.setenv("NL2DATA_GREMLIN_CLIENT_FACTORY", "fixture_gremlin_factory:create")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://fixture.invalid")
    monkeypatch.setenv("AZURE_SEARCH_ENDPOINT", "https://fixture.invalid")
    monkeypatch.setenv("AZURE_SEARCH_INDEX", "fixture")
    monkeypatch.setattr(main, "AzureCliCredential", AsyncResource)
    monkeypatch.setattr(main, "SyncAzureCliCredential", SyncResource)
    monkeypatch.setattr(main, "azure_client", lambda *_: AsyncResource())
    monkeypatch.setattr(main, "AzureRestTransport", FixtureSearch)
    monkeypatch.setattr(main, "AzureModels", lambda *args, **kwargs: FixtureModel())
    app = main.create_app()
    profile = "local-graph-fixture" if graph_mode == "fixture" else "owner-live"
    with TestClient(app) as client:
        page = client.get("/").text
        assert "baseline" in page and "proposed" in page and profile in page and "evaluation" in page
        for engine in ("baseline", "proposed"):
            response = client.post("/api/runs", json={"engine": engine, "target": "financial",
                "profile": profile, "question": "initial"})
            assert response.status_code == 202
            run_id = response.json()["run_id"]
            for _ in range(300):
                view = client.get(f"/api/runs/{run_id}").json()
                if view["status"].lower() in ("completed", "failed"):
                    break
                time.sleep(.05)
            assert view["status"].lower() == "completed", view
            assert client.get(f"/api/runs/{run_id}/result").status_code == 200
            evidence = client.get(f"/api/runs/{run_id}/evidence").json()
            assert evidence["profile"]["name"] == profile
            assert evidence["profile"]["max_clarification_turns"] == 3
            assert evidence["profile"]["max_correction_attempts"] == 2
            runtime = evidence["profile"]["runtime"]
            assert runtime["graph_mode"] == graph_mode and runtime["search_mode"] == "hybrid"
            assert runtime["search_index"] == "fixture" and len(runtime["source_sha256"]) == 64
            assert runtime["graph"]["depth"] == 2 and runtime["retrieval"]["token_budget"] == 4000
            assert "conninfo" not in json.dumps(runtime)
            if graph_mode == "cosmos":
                assert runtime["gremlin_client_version"] == "3.8.2"
                assert runtime["gremlin_factory"] == "fixture_gremlin_factory:create"
        for engine in ("baseline", "proposed"):
            response = client.post("/api/runs", json={"engine": engine, "target": "financial",
                "profile": "evaluation", "question": "repeat_clarify"})
            assert response.status_code == 202
            run_id = response.json()["run_id"]
            for _ in range(300):
                view = client.get(f"/api/runs/{run_id}").json()
                if view["status"] == "WAITING":
                    break
                time.sleep(.05)
            assert view["status"] == "WAITING" and view["initial_action"] == "CLARIFY"
            waiting_evidence = client.get(f"/api/runs/{run_id}/evidence").json()
            snapshot = waiting_evidence["profile"]
            assert snapshot["version"] == "2" and snapshot["processing_timeout_seconds"] == 120
            assert snapshot["runtime"] == runtime
            assert len(snapshot["prompt_version"]) == len(runtime["schema_sha256"]) == 64
            assert runtime["search"]["transport_max_attempts"] == 2
            assert runtime["search"]["transport_concurrency"] == 4
            assert runtime["graph"]["search_concurrency"] == 4
            assert client.post(f"/api/runs/{run_id}/clarifications", json={"reply": "fixture"}).status_code == 202
            for _ in range(300):
                view = client.get(f"/api/runs/{run_id}").json()
                if view["status"] in ("COMPLETED", "FAILED"):
                    break
                time.sleep(.05)
            if engine == "baseline":
                assert view["status"] == "FAILED" and view["outcome_reason"] == "clarification_limit"
            else:
                assert view["status"] == "COMPLETED" and view["terminal_action"] == "REFUSE"
                assert view["outcome_reason"] == "clarification_limit"
            assert client.post(f"/api/runs/{run_id}/clarifications", json={"reply": "again"}).status_code == 409
            evidence = client.get(f"/api/runs/{run_id}/evidence").json()
            assert evidence["profile"]["name"] == "evaluation"
            assert evidence["profile"]["max_clarification_turns"] == 1
            assert evidence["profile"]["max_correction_attempts"] == 2
            assert evidence["profile"]["runtime"] == runtime
            assert evidence["profile"] == snapshot
            assert evidence["durations"]["complete"]
            assert all(span["status"] != "running" for span in evidence["spans"])
        if graph_mode == "cosmos":
            graph_client.fail = True
            response = client.post("/api/runs", json={"engine": "proposed", "target": "financial",
                "profile": profile, "question": "initial"})
            run_id = response.json()["run_id"]
            for _ in range(300):
                view = client.get(f"/api/runs/{run_id}").json()
                if view["status"].lower() in ("completed", "failed"):
                    break
                time.sleep(.05)
            assert view["status"] == "FAILED" and view["outcome_reason"] == "failed_retrieval"
            assert client.get(f"/api/runs/{run_id}/result").status_code == 404
    if graph_mode == "cosmos":
        assert graph_client.closed
