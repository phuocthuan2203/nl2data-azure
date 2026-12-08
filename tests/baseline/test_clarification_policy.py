"""Synthetic contract checks; scripted decisions do not test model reasoning."""

import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest

from app.contracts.models import (
    Action, Column, ExecutionStatus, Interaction, QueryResult,
    RetrievalResult, RunStatus, SqlOutcome,
)
from app.contracts.typed_values import encode_value
from app.engines.baseline.engine import BaselineEngine
from tests.baseline.test_reasoning_context import Memory, context


@pytest.mark.parametrize(
    "question, clarification, reply",
    [
        ("Count customers by region", "Do you mean the customer's region or the branch's region?", "Branch region"),
        ("Count accounts for 2025", "Should 2025 refer to account opening or activity?", "Activity"),
        ("Count frequently active accounts", "What minimum number of activities counts as frequent?", "At least two"),
    ],
)
def test_clarification_and_continuation_pass_original_request_and_reply(question, clarification, reply):
    calls = []

    class Retriever:
        async def retrieve(self, request):
            return RetrievalResult(items=())

    class Model:
        async def invoke(self, request):
            instructions, raw = request.content.split("\n\nINPUT DATA (JSON):\n")
            payload = json.loads(raw)
            calls.append(payload)
            assert "Do not silently choose between plausible meanings" in instructions
            assert "Do not reopen a resolved choice" in instructions
            decision = (
                {"action": "clarify", "sql": None, "message": clarification}
                if not payload["clarifications"] else
                {"action": "answer", "sql": "SELECT 1", "message": None}
            )
            return SimpleNamespace(content=json.dumps(decision))

    class Store(Memory):
        async def save_result(self, result):
            self.result = result

    class Executor:
        async def execute(self, request):
            return SqlOutcome(status=ExecutionStatus.SUCCESS, result=QueryResult(
                columns=(Column(name="n", database_type="int4"),),
                rows=((encode_value(1),),), row_count=1, is_complete=True,
            ))

    engine = BaselineEngine(store=Store(), model_factory=lambda _: Model(),
                            retriever_factory=lambda _: Retriever(), executor=Executor(),
                            schema_by_target={"financial": "CREATE TABLE account (id integer);"})
    initial = context().model_copy(update={"original_question": question})
    result = asyncio.run(engine.start(initial))
    assert result.status == RunStatus.WAITING and result.action == Action.CLARIFY
    assert result.response.message == clarification
    assert "?" in clarification and not any(word in clarification.lower() for word in ("column", "table", "code"))
    continued = initial.model_copy(update={"interactions": (Interaction(clarification=clarification, reply=reply),)})
    resumed = asyncio.run(engine.resume(continued))
    assert resumed.status == RunStatus.COMPLETED and resumed.action == Action.ANSWER
    assert len(calls) == 2
    assert calls[1]["original_question"] == question
    assert calls[1]["clarifications"] == [{"clarification": clarification, "reply": reply}]


def test_grounding_and_continuation_fixture_expose_material_choices():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE account (id INTEGER, customer_region TEXT, branch_region TEXT, opened TEXT, status TEXT);
        CREATE TABLE activity (account_id INTEGER, day TEXT, amount INTEGER);
        INSERT INTO account VALUES (1,'North','South','2024-01-01','C'),
                                   (2,'South','South','2025-01-01','O'),
                                   (3,'North','North','2025-01-01','C');
        INSERT INTO activity VALUES (1,'2025-01-01',10),(1,'2025-02-01',20),
                                    (2,'2024-01-01',30),(3,'2025-01-01',40);
    """)
    # A known codebook maps closed to C; it does not choose a region or date meaning.
    assert db.execute("SELECT count(*) FROM account WHERE status='C'").fetchone() == (2,)
    assert db.execute("SELECT count(*) FROM account WHERE customer_region='North'").fetchone() == (2,)
    assert db.execute("SELECT count(*) FROM account WHERE branch_region='North'").fetchone() == (1,)
    assert db.execute("SELECT count(*) FROM account WHERE opened >= '2025-01-01'").fetchone() == (2,)
    assert db.execute("SELECT count(DISTINCT account_id) FROM activity WHERE day >= '2025-01-01'").fetchone() == (2,)
    # Explicit filter, projection and ordering survive a reply selecting activity date.
    rows = db.execute("""SELECT a.id, sum(t.amount) FROM account a JOIN activity t ON t.account_id=a.id
        WHERE a.status='C' AND t.day >= '2025-01-01' GROUP BY a.id ORDER BY sum(t.amount) DESC""").fetchall()
    assert rows == [(3, 40), (1, 30)]
    db.close()


def test_prompt_distinguishes_answerable_business_knowledge_from_missing_grounding():
    prompt = BaselineEngine(store=Memory(), model_factory=None, retriever_factory=None,
                            executor=None, schema_by_target={}).prompt.text
    assert "defined business term in the supplied context is grounding to use" in prompt
    assert "codebook listing possible values does not decide" in prompt
    assert "Missing essential grounding alone calls for unavailable" in prompt
    assert "Do not ask when the request and supplied grounding already resolve the choice" in prompt
