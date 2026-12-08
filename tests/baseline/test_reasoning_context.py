"""Offline prompt-boundary and synthetic semantic regression checks."""

import asyncio
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.contracts.models import (
    ExecutionProfile,
    Interaction,
    KnowledgeItem,
    RetrievalResult,
    RunContext,
    RunStatus,
)
from app.engines.baseline.engine import BaselineEngine, Decision
from app.integrations.sql.executor import validate_sql


class Memory:
    def __init__(self):
        self.spans = {}

    async def save_span(self, span):
        self.spans[span.span_id] = span


def context(interactions=()):
    return RunContext(
        run_id=uuid4(), owner_id="owner", engine="baseline", target="financial",
        original_question='Synthetic request: "amount"; preserve ordering.',
        interactions=interactions,
        profile=ExecutionProfile(
            name="fixture", version="1", model="fixture", max_clarification_turns=2,
            max_correction_attempts=0, sql_timeout_seconds=1, processing_timeout_seconds=2,
            knowledge_version="v1", data_version="v1", prompt_version="v1",
        ),
    )


def test_rendered_request_contains_full_grounding_history_and_retrieval_limits():
    seen = []
    interactions = (Interaction(clarification="Which cohort?", reply="Existing accounts"),)
    schema = Path("data/financial/schema/schema.sql").read_text()
    item = KnowledgeItem(knowledge_id="synthetic", content="Code X is incoming",
                         rank=1, provenance="fixture")

    class Retriever:
        async def retrieve(self, request):
            assert request.history == interactions
            assert request.needs == ()
            return RetrievalResult(items=(item,), limits_reached=("token_budget",))

    class Model:
        async def invoke(self, request):
            seen.append(request)
            return SimpleNamespace(content=json.dumps({
                "action": "clarify", "sql": None, "message": "Which date?"
            }))

    engine = BaselineEngine(store=Memory(), model_factory=lambda _: Model(),
                            retriever_factory=lambda _: Retriever(), executor=None,
                            schema_by_target={"financial": schema})
    result = asyncio.run(engine.start(context(interactions)))
    assert result.status == RunStatus.WAITING
    assert len(seen) == 1
    instructions, payload = seen[0].content.split("\n\nINPUT DATA (JSON):\n", 1)
    payload = json.loads(payload)
    assert instructions == engine.prompt.text
    assert payload == {
        "original_question": 'Synthetic request: "amount"; preserve ordering.',
        "clarifications": [{"clarification": "Which cohort?", "reply": "Existing accounts"}],
        "structural_schema": schema,
        "business_knowledge": [item.model_dump(mode="json")],
        "retrieval_limits": ["token_budget"],
    }
    assert seen[0].output_schema["properties"]["action"]["enum"] == [
        "answer", "clarify", "refuse", "unavailable"
    ]


@pytest.mark.parametrize("limits", [(), ("token_budget",)])
def test_technical_grounding_gap_is_failure_not_user_clarification_or_refusal(limits):
    class Retriever:
        async def retrieve(self, request):
            return RetrievalResult(items=(), limits_reached=limits)

    class Model:
        async def invoke(self, request):
            return SimpleNamespace(content=json.dumps({
                "action": "unavailable", "sql": None, "message": "Missing code mapping"
            }))

    engine = BaselineEngine(store=Memory(), model_factory=lambda _: Model(),
                            retriever_factory=lambda _: Retriever(), executor=None,
                            schema_by_target={"financial": "CREATE TABLE t (id integer);"})
    result = asyncio.run(engine.start(context()))
    assert result.status == RunStatus.FAILED
    assert result.action is None
    assert result.error.code == "insufficient_grounding"
    assert result.error.stage == "grounding"


@pytest.mark.parametrize("sql,message", [("SELECT 1", "Missing mapping"), (None, None)])
def test_unavailable_requires_only_a_nonempty_message(sql, message):
    with pytest.raises(ValidationError):
        Decision(action="unavailable", sql=sql, message=message)


def test_synthetic_semantics_separate_snapshot_matches_from_requirements():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE loans (id INTEGER, district TEXT, amount INTEGER, status TEXT);
        INSERT INTO loans VALUES (1,'A',10,'F'),(2,'A',20,'F'),(3,'A',40,'R'),
                                 (4,'B',100,'F'),(5,NULL,30,'F');
        CREATE TABLE events (id INTEGER, account_id INTEGER, day TEXT);
        INSERT INTO events VALUES (1,1,'2025-01-01'),(2,1,'2025-01-01'),
                                  (3,1,'2025-01-02');
    """)
    # A peer's own amount must be removed from both numerator and denominator.
    inclusive = db.execute("SELECT avg(amount) FROM loans WHERE district='A' AND status='F'").fetchone()[0]
    peer = db.execute("SELECT avg(amount) FROM loans WHERE district='A' AND status='F' AND id<>1").fetchone()[0]
    assert (inclusive, peer) == (15, 20)
    # Tie ordering, NULL groups, and repeated events need fixtures that expose them.
    assert db.execute("SELECT id FROM loans ORDER BY status, id DESC LIMIT 3").fetchall() == [(5,), (4,), (2,)]
    assert db.execute("SELECT count(*) FROM loans WHERE district IS NOT NULL").fetchone() == (4,)
    assert db.execute("SELECT count(DISTINCT day) FROM events WHERE account_id=1").fetchone() == (2,)
    assert db.execute("SELECT count(*) FROM events WHERE account_id=1").fetchone() == (3,)
    db.close()


def test_postgresql_date_bucket_candidate_parses_with_date_cast():
    # Parsing checks shape, not execution, result types, or model reasoning.
    validate_sql("SELECT date_trunc('month', occurred_at)::date AS month_start, "
                 "count(*) FROM events GROUP BY 1 ORDER BY 1")


def test_synthetic_role_code_cardinality_and_pooled_denominator():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE account (id INTEGER, district TEXT);
        CREATE TABLE instruction (account_id INTEGER, category TEXT, destination INTEGER);
        CREATE TABLE participant (account_id INTEGER, role TEXT);
        INSERT INTO account VALUES (1,'A'),(2,'A'),(3,'B'),(4,'B'),(5,'B'),(6,'B');
        INSERT INTO instruction VALUES (1,'I',7),(1,'I',7),(2,'I',7),(3,'P',8);
        INSERT INTO participant VALUES (1,'O'),(1,'D'),(2,'O'),(3,'O');
    """)
    # Encoded instruction category and distinct source accounts survive multiplicity.
    rows = db.execute("""SELECT i.destination, count(DISTINCT i.account_id)
        FROM instruction i JOIN participant p ON p.account_id=i.account_id
        WHERE i.category='I' AND p.role='O' GROUP BY i.destination""").fetchall()
    assert rows == [(7, 2)]
    # Two of six accounts, not the unweighted mean of district shares (2/2 and 0/4).
    pooled = db.execute("""SELECT count(DISTINCT i.account_id) * 1.0 / count(DISTINCT a.id)
        FROM account a LEFT JOIN instruction i ON i.account_id=a.id AND i.category='I'""").fetchone()[0]
    assert pooled == pytest.approx(1 / 3)
    assert pooled != pytest.approx((2 / 2 + 0 / 4) / 2)
    db.close()
