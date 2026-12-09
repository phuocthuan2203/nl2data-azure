"""Offline handoff regressions; scripted verdicts do not measure model accuracy."""

import asyncio
import sqlite3

import pytest

from app.contracts.models import Column, ErrorInfo, ExecutionStatus, QueryResult, SqlOutcome
from app.contracts.typed_values import decode_value, encode_value
from app.engines.proposed.models import DIMENSIONS, Plan, Validation
from app.engines.proposed.orchestrator import ProposedOrchestrator
from app.observability.recorder import EvidenceRecorder
from test_core import MemoryStore, context
from test_semantic_validation import Interpreter, Retriever


REQUIREMENTS = ("Use active customers", "Include paid orders only", "Join orders to their customer",
                "Sum amounts per region", "Order totals descending")
CORRECT = ("SELECT c.region, SUM(o.amount) AS total FROM customers c JOIN orders o "
           "ON c.id = o.customer_id WHERE c.active = 1 AND o.paid = 1 "
           "GROUP BY c.region ORDER BY total DESC")
CASES = [
    ("population", CORRECT.replace("c.active = 1 AND ", "")),
    ("predicate", CORRECT.replace(" AND o.paid = 1", "")),
    ("relationship", CORRECT.replace("c.id = o.customer_id", "c.id != o.customer_id")),
    ("aggregation", CORRECT.replace("SUM(o.amount)", "COUNT(o.amount)")),
    ("ordering", CORRECT.replace("total DESC", "total ASC")),
]


class SqliteExecutor:
    async def execute(self, request):
        db = sqlite3.connect(":memory:")
        try:
            db.executescript("""CREATE TABLE customers(id integer, region text, active integer);
                CREATE TABLE orders(customer_id integer, amount integer, paid integer);
                INSERT INTO customers VALUES (1,'North',1),(2,'South',1),(3,'West',0);
                INSERT INTO orders VALUES (1,10,1),(1,30,0),(2,20,1),(3,100,1);""")
            try:
                cursor = db.execute(request.sql)
                rows = cursor.fetchall()
            except sqlite3.Error as exc:
                return SqlOutcome(status=ExecutionStatus.EXECUTION_ERROR,
                    error=ErrorInfo(code="42703", message=str(exc), stage="execute"))
            return SqlOutcome(status=ExecutionStatus.SUCCESS, result=QueryResult(
                columns=tuple(Column(name=c[0], database_type="text") for c in cursor.description),
                rows=tuple(tuple(encode_value(v) for v in row) for row in rows),
                row_count=len(rows), is_complete=True))
        finally:
            db.close()


class Planner:
    def __init__(self, sqls):
        self.sqls, self.requests = iter(sqls), []

    async def run(self, request):
        self.requests.append(request)
        return Plan(decision="PROCEED", sql=next(self.sqls), reason="fixture", requirements=REQUIREMENTS)


class Validator:
    def __init__(self, verdicts, omit=False):
        self.verdicts, self.requests, self.omit = iter(verdicts), [], omit

    async def run(self, request):
        self.requests.append(request)
        verdict = next(self.verdicts)
        requirements = request["planner_requirements"][:-1] if self.omit else request["planner_requirements"]
        return Validation(verdict=verdict, reason="fixture", evidence="fixture",
            correction="Repair the identified defect" if verdict == "REVISE" else None,
            missing_knowledge=(), requirements=tuple({"requirement": r,
                "status": "UNMET" if verdict == "REVISE" and i == 0 else "SUPPORTED",
                "evidence": "scripted fixture assessment"} for i, r in enumerate(requirements)),
            dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE",
                "evidence": "fixture"} for d in DIMENSIONS))


def exercise(sqls, verdicts, omit=False):
    ctx, store = context(), MemoryStore()
    ctx = ctx.model_copy(update={"original_question": "For active customers, sum paid orders by region, highest total first."})
    planner, validator = Planner(sqls), Validator(verdicts, omit)
    board = asyncio.run(ProposedOrchestrator(Interpreter(), planner, Retriever(), SqliteExecutor(),
        EvidenceRecorder(store, ctx.run_id), store, "synthetic customer and order schema",
        validator=validator).run(ctx))
    return board, planner, validator, store


def values(execution):
    return [tuple(decode_value(v) for v in row) for row in execution.outcome.result.rows]


@pytest.mark.parametrize("kind,wrong", CASES)
def test_executable_wrong_candidate_cannot_hide_planner_requirement(kind, wrong):
    board, planner, validator, _ = exercise([wrong], ["ACCEPT"], omit=True)
    assert board.execution_outcomes[0].outcome.status == ExecutionStatus.SUCCESS
    assert values(board.execution_outcomes[0]) != [("South", 20), ("North", 10)]
    assert board.stage == "failed:validator" and board.selected_result is None
    assert validator.requests[0]["planner_requirements"] == list(REQUIREMENTS)
    assert planner.requests[0]["question"] == board.original_question
    assert "knowledge" in planner.requests[0] and "intent" in planner.requests[0]
    assert validator.requests[0]["sql"] == wrong


def test_correct_control_is_selected_and_matches_independent_expected_values():
    board, _, _, store = exercise([CORRECT], ["ACCEPT"])
    assert board.stage == "validated" and board.corrections_used == 0
    assert values(board.execution_outcomes[0]) == [("South", 20), ("North", 10)]
    assert store.results[board.selected_result][0].sql == CORRECT


@pytest.mark.parametrize("first,verdicts", [(CASES[1][1], ["REVISE", "ACCEPT"]),
                                           ("SELECT absent FROM customers", ["ACCEPT"])])
def test_correction_rechecks_and_selects_current_result(first, verdicts):
    board, planner, validator, store = exercise([first, CORRECT], verdicts)
    assert board.stage == "validated" and board.corrections_used == 1
    assert planner.requests[1]["previous_plan_requirements"] == list(REQUIREMENTS)
    assert validator.requests[-1]["sql"] == CORRECT
    assert values(board.execution_outcomes[-1]) == [("South", 20), ("North", 10)]
    assert board.validation_records[-1].result_id == board.selected_result
    assert store.results[board.selected_result][0].is_selected
    assert not store.results[board.execution_outcomes[0].result_id][0].is_selected


def test_selected_result_is_the_evidence_delivered_after_correction():
    from app.response import compose_result

    board, _, _, store = exercise([CASES[1][1], CORRECT], ["REVISE", "ACCEPT"])
    execution = board.execution_outcomes[-1]
    record = store.results[board.selected_result][0]
    response = compose_result(run_id=board.run_id, candidate_id=execution.candidate_id, result=record)
    assert response.delivered_result_id == execution.result_id
    assert '"columns": ["region", "total"]' in response.message
    assert '["South", 20]' in response.message and '["North", 10]' in response.message
    assert '["North", 40]' not in response.message


def test_scripted_false_supported_assessments_remain_an_unresolved_limit():
    board, _, _, _ = exercise([CASES[1][1]], ["ACCEPT"])
    assert values(board.execution_outcomes[0]) != [("South", 20), ("North", 10)]
    assert board.stage == "validated"


def test_new_proceeding_plan_requires_requirement_inventory():
    from app.engines.proposed.agents import make_agents

    class Model:
        async def invoke_typed(self, request, output_type):
            return Plan(decision="PROCEED", sql=CORRECT, reason="fixture"), None

    async def run():
        _, planner = make_agents(Model(), context().run_id)
        with pytest.raises(ValueError, match="requirement inventory"):
            await planner.run({"question": "fixture"})

    asyncio.run(run())
