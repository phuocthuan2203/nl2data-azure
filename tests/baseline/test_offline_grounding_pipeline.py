"""Invented fixtures exercise the Baseline boundary without a model or live database."""

import asyncio
import json
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.contracts.models import (
    Column, ExecutionProfile, ExecutionStatus, KnowledgeItem, QueryResult,
    RetrievalResult, RunContext, RunStatus, SqlOutcome,
)
from app.contracts.typed_values import decode_value, encode_value
from app.engines.baseline.engine import BaselineEngine
from app.integrations.sql.executor import validate_sql


SCHEMA = """CREATE TABLE account (id INTEGER PRIMARY KEY, region TEXT);
CREATE TABLE loan (id INTEGER PRIMARY KEY, account_id INTEGER REFERENCES account(id),
                   amount INTEGER, state TEXT);
CREATE TABLE participant (account_id INTEGER REFERENCES account(id), role TEXT);"""
RULE = KnowledgeItem(knowledge_id="fixture-closed", rank=1, provenance="invented fixture",
                     content='{"statement":"F means closed; R means open",'
                             '"physical_grounding":"loan.state",'
                             '"dependencies":[{"knowledge_id":"fixture-owner",'
                             '"statement":"O means owner"}]}')

# Expected rows are stated independently of SQL and include an account without a loan.
CASES = [
    (
        "closed loans by account, retaining accounts with none; order by account id",
        "SELECT a.id, COUNT(l.id) AS n FROM account a LEFT JOIN loan l "
        "ON l.account_id=a.id AND l.state='F' GROUP BY a.id ORDER BY a.id",
        [(1, 1), (2, 1), (3, 1), (4, 0)],
        "SELECT a.id, COUNT(l.id) AS n FROM account a LEFT JOIN loan l "
        "ON l.account_id=a.id WHERE l.state='F' GROUP BY a.id ORDER BY a.id",
    ),
    (
        "sum closed loan amounts for owners by region, retaining unknown region",
        "SELECT a.region, SUM(l.amount) AS total FROM account a JOIN loan l ON l.account_id=a.id "
        "WHERE l.state='F' AND EXISTS (SELECT 1 FROM participant p WHERE p.account_id=a.id "
        "AND p.role='O') GROUP BY a.region ORDER BY a.region IS NULL, a.region",
        [("North", 10), (None, 20)],
        "SELECT a.region, SUM(l.amount) AS total FROM account a JOIN loan l ON l.account_id=a.id "
        "JOIN participant p ON p.account_id=a.id WHERE l.state='F' "
        "GROUP BY a.region ORDER BY a.region IS NULL, a.region",
    ),
    (
        "list closed loans by amount descending with id ascending as tie break",
        "SELECT id, amount FROM loan WHERE state='F' ORDER BY amount DESC, id ASC",
        [(2, 20), (3, 20), (1, 10)],
        "SELECT id, amount FROM loan WHERE state='F' ORDER BY amount DESC, id DESC",
    ),
]


class Store:
    def __init__(self):
        self.spans, self.results = {}, {}

    async def save_span(self, span):
        self.spans[span.span_id] = span

    async def save_result(self, result):
        self.results[result.result_id] = result


class FixtureExecutor:
    """SQLite executes a portable SELECT subset; it is not a PostgreSQL substitute."""
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(SCHEMA + """
            INSERT INTO account VALUES (1,'North'), (2,NULL), (3,'South'), (4,'West');
            INSERT INTO loan VALUES (1,1,10,'F'), (2,2,20,'F'), (3,3,20,'F'),
                                    (4,1,100,'R');
            INSERT INTO participant VALUES (1,'O'), (1,'D'), (2,'O');
        """)

    async def execute(self, request):
        validate_sql(request.sql)
        cursor = self.db.execute(request.sql)
        rows = cursor.fetchall()
        columns = tuple(Column(name=col[0], database_type="sqlite") for col in cursor.description)
        return SqlOutcome(status=ExecutionStatus.SUCCESS, result=QueryResult(
            columns=columns, rows=tuple(tuple(encode_value(v) for v in row) for row in rows),
            row_count=len(rows), is_complete=True))


@pytest.mark.parametrize("question,sql,expected,bad_sql", CASES)
def test_grounding_to_selected_typed_result(question, sql, expected, bad_sql):
    store, executor, seen = Store(), FixtureExecutor(), []

    class Retriever:
        async def retrieve(self, request):
            assert request.question == question
            return RetrievalResult(items=(RULE,), queries=(question,))

    class Model:
        async def invoke(self, request):
            seen.append(json.loads(request.content.split("\n\nINPUT DATA (JSON):\n", 1)[1]))
            return SimpleNamespace(content=json.dumps({"action": "answer", "sql": sql, "message": None}))

    context = RunContext(run_id=uuid4(), owner_id="fixture", engine="baseline", target="fixture",
        original_question=question, profile=ExecutionProfile(name="fixture", version="1",
        model="scripted", max_clarification_turns=0, max_correction_attempts=0,
        sql_timeout_seconds=2, processing_timeout_seconds=5, knowledge_version="fixture",
        data_version="fixture", prompt_version="fixture"))
    engine = BaselineEngine(store=store, model_factory=lambda _: Model(),
        retriever_factory=lambda _: Retriever(), executor=executor, schema_by_target={"fixture": SCHEMA})
    try:
        result = asyncio.run(engine.start(context))
        assert result.status == RunStatus.COMPLETED
        assert seen[0]["structural_schema"] == SCHEMA
        assert seen[0]["business_knowledge"] == [RULE.model_dump(mode="json")]
        evidence = next(s for s in store.spans.values() if s.operation == "baseline")
        knowledge = next(e.payload for e in evidence.events if e.name == "knowledge")
        assert knowledge["items"] == seen[0]["business_knowledge"]
        assert json.loads(knowledge["items"][0]["content"])["dependencies"][0]["knowledge_id"] == "fixture-owner"
        record = store.results[result.result_reference]
        assert result.response.delivered_result_id == record.result_id
        assert record.sql == sql and record.is_selected and not record.is_delivered
        actual = [tuple(decode_value(cell) for cell in row) for row in record.outcome.result.rows]
        assert actual == expected
        validate_sql(bad_sql)
        assert executor.db.execute(bad_sql).fetchall() != expected
    finally:
        executor.db.close()
