import os
import asyncio
import json
import importlib.util
from pathlib import Path
from contextlib import asynccontextmanager
from types import SimpleNamespace
import tiktoken
import uvicorn
from fastapi import FastAPI, Header, HTTPException, Request
from app.product.auth import BOOTSTRAP_EMAIL
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from app.application.run_manager import RunManager
from app.contracts.models import ExecutionProfile
from app.engines.baseline.engine import BaselineEngine
from app.engines.proposed import ProposedEngine
from app.engines.proposed.models import IntentAssessment, Plan, Validation
from app.integrations.gremlin.adapter import CosmosTraversal
from app.integrations.search.adapter import EvidenceSearchRetriever
from app.integrations.sql.executor import ExecutorConfig, PostgresSqlExecutor
from app.knowledge.graph.projection import project
from app.knowledge.graph.retrieval import EvidenceGraphRetriever, GraphRetriever
from app.persistence.store import Store
from app.product.admin.schema import AdminSettings
from app.product.composition import configure_product
from app.product.contracts import VerifiedIdentity

if os.environ.get("ACCEPT_MODE") == "production":
    from app.integrations.llm.adapter import AzureModels as ProductEvidenceModels
else:
    from app.product.evidence.model import ProductEvidenceModels
from app.product.identity.easy_auth import IdentityProfile, get_identity
from app.product.schema import Settings
from app.product.ui.routes import router

spec = importlib.util.spec_from_file_location(
    "w4fixture", os.path.join(os.environ["SOURCE_ROOT"], "tests/integration/test_full_system.py")
)
w4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w4)
url = os.environ["SYNTHETIC_DATABASE_URL"]
port = int(os.environ["SYNTHETIC_UI_PORT"])
pgport = int(os.environ["SYNTHETIC_PG_PORT"])
assert url.rsplit("/", 1)[-1] == "product_dev_disposable"
db = create_async_engine(url)
store = Store(db)
graph = project()
traversal = CosmosTraversal(w4.GraphTransport(graph), graph["target"], graph["version"])
encoding = tiktoken.get_encoding("cl100k_base")


def count_tokens(value):
    return len(encoding.encode(value))


executor = PostgresSqlExecutor(
    ExecutorConfig(
        target="financial",
        database="financial",
        conninfo=os.environ.get(
            "T2_PARITY_CONNINFO", f"host=127.0.0.1 port={pgport} dbname=financial user=wp07_reader"
        ),
    )
)


def models(recorder, parent=None):
    class Fixture:
        def __init__(self):
            async def create(**body):
                if '"original_question": "slow"' in body["messages"][0]["content"]:
                    await asyncio.sleep(1.5)
                if "response_format" in body:
                    schema = body["response_format"]["json_schema"]["schema"]
                    if schema.get("title") == "Decision":
                        prompt = body["messages"][0]["content"]
                        query = (
                            "SELECT extract(year FROM date)::int AS year, count(*) FROM trans GROUP BY 1 ORDER BY 1"
                            if "transactions by year" in prompt
                            else "SELECT status, count(*) FROM loan GROUP BY status ORDER BY status"
                            if "loan status" in prompt
                            else None
                        )
                        refuse = '"original_question": "refuse"' in prompt
                        if '"original_question": "sqlfail"' in prompt:
                            query = "SELECT missing_column FROM example"
                        content = json.dumps(
                            {
                                "action": "refuse" if refuse else "answer",
                                "sql": None
                                if refuse
                                else query
                                or (
                                    "SELECT generate_series(1,35) AS value"
                                    if '"original_question": "rows"' in prompt
                                    else "SELECT sum(amount) FROM example"
                                ),
                                "message": "Synthetic refusal." if refuse else None,
                            }
                        )
                    else:
                        typ = {
                            "IntentAssessment": IntentAssessment,
                            "Plan": Plan,
                            "Validation": Validation,
                        }[schema["title"]]
                        original = body["messages"][0]["content"]
                        prefix, payload = original.rsplit("\n", 1)
                        synthetic = json.loads(payload)
                        question = synthetic.get("question")
                        if question == "total amount":
                            synthetic["question"] = "correction"
                        elif question in ("transactions by year", "loan status"):
                            synthetic["question"] = "initial"
                        out, _ = await w4.Model().invoke_typed(
                            SimpleNamespace(content=prefix + "\n" + json.dumps(synthetic)), typ
                        )
                        updates = {"reason": out.reason if question == "clarify" else "T2_SYNTHETIC_PRIVATE_MARKER"}
                        if typ is Plan and question in ("transactions by year", "loan status"):
                            updates["sql"] = (
                                "SELECT extract(year FROM date)::int AS year, count(*) FROM trans GROUP BY 1 ORDER BY 1"
                                if question == "transactions by year"
                                else "SELECT status, count(*) FROM loan GROUP BY status ORDER BY status"
                            )
                        content = out.model_copy(update=updates).model_dump_json()
                else:
                    content = json.dumps(
                        {
                            "action": "answer",
                            "sql": (
                                "SELECT generate_series(1,35) AS value"
                                if '"original_question": "rows"' in body["messages"][0]["content"]
                                else "SELECT sum(amount) FROM example"
                            ),
                            "message": None,
                        }
                    )
                return SimpleNamespace(
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(refusal=None, content=content),
                            finish_reason="stop",
                        )
                    ],
                    usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2),
                    _request_id="synthetic",
                )

            self.recorded = ProductEvidenceModels(
                SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))),
                recorder,
                max_attempts=1,
                parent_span_id=parent,
            )

        async def invoke(self, request):
            return await self.recorded.invoke(request)

        async def invoke_typed(self, request, output_type):
            return await self.recorded.invoke_typed(request, output_type)

    return Fixture()


def search(recorder):
    return EvidenceSearchRetriever(
        w4.SearchTransport(), lambda _: None, recorder, count_tokens, mode="lexical"
    )


def graph_search(recorder):
    return EvidenceGraphRetriever(
        GraphRetriever(search(recorder), traversal, count_tokens), recorder
    )


schema = (
    (Path(os.environ["SOURCE_ROOT"]) / "data/financial/schema/schema.sql").read_text()
    if os.environ.get("T2_PARITY_CONNINFO")
    else "CREATE TABLE example (amount integer);"
)
engines = {
    "baseline": BaselineEngine(
        store=store,
        model_factory=models,
        retriever_factory=search,
        executor=executor,
        schema_by_target={"financial": schema},
    ),
    "proposed": ProposedEngine(
        store=store,
        model_factory=models,
        retriever_factory=graph_search,
        executor=executor,
        schema_by_target={"financial": schema},
    ),
}
profile = ExecutionProfile(
    name="fixture",
    version="1",
    model="fixture",
    max_clarification_turns=2,
    max_correction_attempts=2,
    sql_timeout_seconds=3,
    processing_timeout_seconds=30,
    knowledge_version="i1-financial-v1",
    data_version="fixture",
    prompt_version="fixture",
)
manager = RunManager(store, engines, {"fixture": profile})


@asynccontextmanager
async def lifespan(app):
    async with async_sessionmaker(db).begin() as s:
        s.add(Settings(id=1, admission_enabled=True))
        s.add(AdminSettings(id=1, initial_credits=30, enabled_engines=["baseline", "proposed"]))
    await manager.open()
    try:
        yield
    finally:
        await manager.close()
        await db.dispose()


app = FastAPI(lifespan=lifespan)
configure_product(
    app,
    manager,
    db,
    browser_origin=f"http://127.0.0.1:{port}",
    allow_insecure_local_origin=True,
    ui_router=router,
)


async def identity(request: Request, x_accept_identity: str = Header(default="")):
    x_accept_identity = x_accept_identity or request.cookies.get("test_identity", "owner")
    if x_accept_identity == "none":
        raise HTTPException(401, "Synthetic identity required")
    subject = {"owner": "evidence-fixture", "admin": "fixture-admin"}.get(
        x_accept_identity, "other-fixture"
    )
    email = BOOTSTRAP_EMAIL if x_accept_identity == "admin" else subject + "@example.test"
    return IdentityProfile(VerifiedIdentity("google", subject, email, True), subject)


app.dependency_overrides[get_identity] = identity
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
