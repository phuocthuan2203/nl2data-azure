"""Deterministic contract tests; fixtures do not measure model semantic accuracy."""

import asyncio
import sqlite3

import pytest
from pydantic import ValidationError

from app.contracts.models import (
    Column, ErrorInfo, ExecutionStatus, Interaction, KnowledgeItem, QueryResult, RetrievalResult, SqlOutcome,
)
from app.contracts.typed_values import encode_value
from app.engines.proposed.models import DIMENSIONS, IntentAssessment, Plan, RequirementStatus, SemanticRequirement, Validation
from app.engines.proposed.orchestrator import ProposedOrchestrator, _output_type_conflicts
from app.observability.recorder import EvidenceRecorder
from test_core import MemoryStore, context


def assessment(verdict="ACCEPT", status="SUPPORTED", *, missing=(), correction=None):
    return Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict=verdict, reason="fixture", evidence="fixture evidence",
        correction=correction, missing_knowledge=missing,
        requirements=({"requirement": "sum eligible invoices", "status": status,
                       "evidence": "fixture evidence"},))


class Interpreter:
    async def run(self, request):
        return IntentAssessment(decision="PROCEED", intent="count all invoices",
                                knowledge_needs=("eligibility definition",), reason="fixture")


class Planner:
    def __init__(self, statements):
        self.statements = iter(statements)
        self.requests = []

    async def run(self, request):
        self.requests.append(request)
        return Plan(decision="PROCEED", sql=next(self.statements), reason="fixture")


class Retriever:
    def __init__(self):
        self.requests = []

    async def retrieve(self, request):
        self.requests.append(request)
        return RetrievalResult(items=(), limits_reached=("coverage_unverified:irrelevant",))


class Executor:
    async def execute(self, request):
        return SqlOutcome(status=ExecutionStatus.SUCCESS,
            result=QueryResult(columns=(), rows=(), row_count=0, is_complete=True))


class Validator:
    def __init__(self, outputs):
        self.outputs, self.requests = iter(outputs), []

    async def run(self, request):
        self.requests.append(request)
        output = next(self.outputs)
        if isinstance(output, Exception):
            raise output
        return output


def run(statements, outputs, quota=2, interactions=(), question="What is the total of eligible invoices?", executor=None):
    ctx, store = context(), MemoryStore()
    ctx = ctx.model_copy(update={"original_question": question,
        "interactions": interactions,
        "profile": ctx.profile.model_copy(update={"max_correction_attempts": quota})})
    planner, retriever, validator = Planner(statements), Retriever(), Validator(outputs)
    board = asyncio.run(ProposedOrchestrator(Interpreter(), planner, retriever, executor or Executor(),
        EvidenceRecorder(store, ctx.run_id), store, "synthetic schema", validator=validator).run(ctx))
    return board, planner, retriever, validator, store


def typed_result(name, database_type):
    return QueryResult(columns=(Column(name=name, database_type=database_type),),
                       rows=(), row_count=0, is_complete=True)


@pytest.mark.parametrize("question,actual,expected", [
    ("Output column day must be of type date.", "timestamptz", True),
    ("Output column day must be of type date.", "date", False),
    ("Output column total must be of type bigint.", "int8", False),
    ("Output column total must be of type bigint.", "numeric", True),
    ("Show dates by day.", "timestamptz", False),
    ("Output column day must be of type date.", "oid:99999", False),
    ("Do not require output column day must be of type date.", "timestamptz", False),
])
def test_explicit_type_check_is_conservative(question, actual, expected):
    name = "total" if "total" in question else "day"
    assert bool(_output_type_conflicts(question, (), typed_result(name, actual))) is expected


def test_type_conflict_triggers_correction_and_preserves_requirements():
    class TypedExecutor:
        async def execute(self, request):
            kind = "timestamptz" if request.sql == "SELECT 1" else "date"
            return SqlOutcome(status=ExecutionStatus.SUCCESS, result=typed_result("day", kind))

    accepted = assessment().model_copy(update={"requirements": (
        assessment().requirements[0], SemanticRequirement(requirement="Output column day must be of type date",
                                                           status="SUPPORTED", evidence="date metadata"))})
    board, planner, _, validator, _ = run(["SELECT 1", "SELECT 2"], [assessment(), accepted],
        question="Show the results. Output column day must be of type date.", executor=TypedExecutor())
    assert board.stage == "validated" and board.corrections_used == 1
    assert board.validation_records[0].assessment.verdict == "REVISE"
    assert "timestamptz" in planner.requests[1]["feedback"]["evidence"]
    assert "date" in planner.requests[1]["feedback"]["instruction"]
    assert len(validator.requests[1]["correction_context"]["previous_validation"]["requirements"]) == 2


def test_matching_type_accepts_without_correction():
    class TypedExecutor:
        async def execute(self, request):
            return SqlOutcome(status=ExecutionStatus.SUCCESS, result=typed_result("day", "date"))

    board, planner, _, _, _ = run(["SELECT 1"], [assessment()],
        question="Output column day must be of type date.", executor=TypedExecutor())
    assert board.stage == "validated" and board.corrections_used == 0
    assert len(planner.requests) == 1


def test_clarification_and_conflicting_or_duplicate_contracts():
    result = typed_result("day", "timestamptz")
    reply = Interaction(clarification="Which type?", reply="Output column day must be of type date.")
    assert _output_type_conflicts("Show the day", (reply,), result)
    assert not _output_type_conflicts("Output column day must be of type timestamp.", (reply,), result)
    duplicate = result.model_copy(update={"columns": result.columns * 2})
    assert not _output_type_conflicts("Output column day must be of type date.", (), duplicate)


@pytest.mark.parametrize("actual,expected", [("date", []), ("timestamptz", [("period", "date", "timestamptz")]),
                                           ("oid:99999", [])])
def test_anonymous_type_contract_with_one_output_column(actual, expected):
    assert _output_type_conflicts("The output column must be of type date.", (),
                                  typed_result("period", actual)) == expected


def test_anonymous_type_contract_does_not_guess_between_columns_or_conflicting_requests():
    columns = (Column(name="period", database_type="timestamptz"),
               Column(name="total", database_type="numeric"))
    multiple = QueryResult(columns=columns, rows=(), row_count=0, is_complete=True)
    assert not _output_type_conflicts("The output column must be of type date.", (), multiple)
    reply = Interaction(clarification="Which output type?", reply="The output column must be of type timestamp.")
    assert not _output_type_conflicts("The output column must be of type date.", (reply,),
                                      typed_result("period", "timestamptz"))
    assert not _output_type_conflicts("Do not require the output column must be of type date.", (),
                                      typed_result("period", "timestamptz"))
    assert not _output_type_conflicts(
        "Output column period must be of type timestamp. The output column must be of type date.", (),
        typed_result("PERIOD", "timestamptz"))


def test_anonymous_type_conflict_reaches_correction():
    class TypedExecutor:
        async def execute(self, request):
            kind = "timestamptz" if request.sql == "SELECT 1" else "date"
            return SqlOutcome(status=ExecutionStatus.SUCCESS, result=typed_result("period", kind))

    accepted = assessment().model_copy(update={"requirements": (
        assessment().requirements[0], SemanticRequirement(requirement="Output column period must be of type date",
                                                           status="SUPPORTED", evidence="date metadata"))})
    board, planner, _, _, _ = run(["SELECT 1", "SELECT 2"], [assessment(), accepted],
        question="The output column must be of type date.", executor=TypedExecutor())
    assert board.stage == "validated" and board.corrections_used == 1
    assert "period" in planner.requests[1]["feedback"]["evidence"]
    assert "timestamptz" in planner.requests[1]["feedback"]["evidence"]


@pytest.mark.parametrize("columns", [
    (("month", "timestamptz"), ("amount", "numeric")),
    (("amount", "numeric"), ("month", "timestamptz")),
    (("month", "date"), ("amount", "numeric")),
    (("month", "date"), ("updated_at", "timestamptz"), ("amount", "numeric")),
])
def test_natural_language_date_bucket_cannot_be_bound_to_an_output_column(columns):
    # The engineering probe supplies no alias or output position; metadata cannot identify its date bucket.
    question = ("For January through March 1998, show the sum of outgoing transaction amounts by month. "
                "Use the first day of each month as a date, ordered ascending.")
    result = QueryResult(columns=tuple(Column(name=name, database_type=kind) for name, kind in columns),
                         rows=(), row_count=0, is_complete=True)
    assert _output_type_conflicts(question, (), result) == []


@pytest.mark.parametrize("status", ["UNMET", "CONTRADICTED", "MISSING_EVIDENCE"])
def test_accept_rejects_unmet_or_contradicted_material_requirements(status):
    with pytest.raises(ValidationError):
        assessment(status=status)


def test_accept_rejects_necessary_missing_knowledge():
    with pytest.raises(ValidationError):
        assessment(missing=("invoice eligibility definition",))


def test_supported_accept_with_irrelevant_coverage_warning():
    board, _, _, validator, _ = run(["SELECT 1"], [assessment()])
    assert board.stage == "validated" and board.selected_result is not None
    request = validator.requests[0]
    assert request["knowledge"]["limits_reached"] == ["coverage_unverified:irrelevant"]
    assert request["question"] == "What is the total of eligible invoices?"
    assert request["intent"]["intent"] == "count all invoices"
    assert "correction_context" not in request


def test_targeted_retrieval_and_independent_revalidation():
    revise = assessment("REVISE", "MISSING_EVIDENCE", missing=("invoice eligibility definition",),
                        correction="Retrieve invoice eligibility definition and apply the eligible filter")
    board, planner, retriever, validator, _ = run(["SELECT 1", "SELECT 2"], [revise, assessment()])
    assert board.stage == "validated" and board.corrections_used == 1
    assert retriever.requests[1].needs == ("invoice eligibility definition",)
    assert planner.requests[1]["feedback"]["missing_knowledge"] == ["invoice eligibility definition"]
    previous = validator.requests[1]["correction_context"]
    assert previous["attempt"] == 1
    assert previous["previous_validation"]["requirements"][0]["status"] == "MISSING_EVIDENCE"
    assert previous["feedback"]["instruction"] == revise.correction
    assert validator.requests[1]["sql"] == "SELECT 2"
    assert validator.requests[1]["question"] == validator.requests[0]["question"]
    assert "plan" not in validator.requests[1]


def test_correction_exhaustion_and_no_progress():
    revise = assessment("REVISE", "UNMET", correction="Use an aggregate")
    board, _, _, _, _ = run(["SELECT 1", "SELECT 2"], [revise, revise], quota=1)
    assert board.stage == "failed:correction_exhausted" and board.selected_result is None
    board, _, _, validator, _ = run(["SELECT 1", "select 1;"], [revise])
    assert board.stage == "failed:no_progress" and len(validator.requests) == 1


def test_clarification_and_technical_output_failure_are_distinct():
    clarify = assessment("CLARIFY", "MISSING_EVIDENCE")
    board, _, _, _, _ = run(["SELECT 1"], [clarify])
    assert board.stage == "clarify" and board.selected_result is None
    board, _, _, _, _ = run(["SELECT 1"], [ValueError("malformed structured output")])
    assert board.stage == "failed:validator" and board.selected_result is None


def test_selection_boundary_rejects_legacy_or_invalid_assessment():
    legacy = assessment().model_copy(update={"requirements": ()})
    invalid = assessment().model_copy(update={"missing_knowledge": ("customer role mapping",)})
    for output in (legacy, invalid):
        board, _, _, _, store = run(["SELECT 1"], [output])
        assert board.stage == "failed:validator" and board.selected_result is None
        assert all(not saved[0].is_selected for saved in store.results.values())


def test_original_question_and_confirmed_clarification_reach_validator():
    interaction = Interaction(clarification="Which currency?", reply="Only euros")
    contradiction = Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict="REVISE", reason="Intent omits the euro restriction",
        evidence="Confirmed clarification requires euros", correction="Filter to euros",
        missing_knowledge=(), requirements=({"requirement": "only euros",
        "status": "CONTRADICTED", "evidence": "The current candidate has no currency filter"},))
    board, _, _, validator, _ = run(["SELECT 1", "SELECT 2"], [contradiction, assessment().model_copy(update={"requirements": contradiction.requirements and (contradiction.requirements[0].model_copy(update={"status": RequirementStatus.SUPPORTED}),)})],
                                     interactions=(interaction,))
    assert board.stage == "validated"
    assert validator.requests[0]["history"] == [{"clarification": "Which currency?", "reply": "Only euros"}]
    assert validator.requests[1]["correction_context"]["previous_validation"]["requirements"][0]["status"] == "CONTRADICTED"


def test_relationship_mapping_missing_triggers_targeted_retrieval():
    revise = Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict="REVISE", reason="Employee assignment does not establish manager role",
        evidence="The relationship mapping is absent", correction="Retrieve the manager role mapping",
        missing_knowledge=("Meaning of manager role in employee assignments",), requirements=({
            "requirement": "count department managers", "status": "MISSING_EVIDENCE",
            "evidence": "No role mapping supplied"},))
    accepted = Validation(dimension_assessments=tuple({"dimension": d, "applicability": "APPLICABLE", "evidence": "synthetic evidence"} for d in DIMENSIONS), verdict="ACCEPT", reason="supported", evidence="mapping and SQL",
        correction=None, missing_knowledge=(), requirements=({"requirement": "count department managers",
        "status": "SUPPORTED", "evidence": "role mapping and SQL"},))
    board, _, retriever, _, _ = run(["SELECT 1", "SELECT 2"], [revise, accepted],
                                     question="How many department managers are there?")
    assert board.stage == "validated"
    assert retriever.requests[1].needs == ("Meaning of manager role in employee assignments",)


def test_accept_without_fixed_dimensions_is_not_selected():
    output = assessment().model_copy(update={"dimension_assessments": ()})
    board, _, _, _, _ = run(["SELECT 1"], [output])
    assert board.stage == "failed:validator" and board.selected_result is None


def test_correction_cannot_drop_previously_assessed_requirement():
    revise = Validation(verdict="REVISE", reason="direction is reversed",
        evidence="SQL selects outgoing but codebook says incoming", correction="Use incoming code",
        missing_knowledge=(), requirements=(
            {"requirement": "incoming direction", "status": "CONTRADICTED", "evidence": "wrong code"},
            {"requirement": "destination is present", "status": "SUPPORTED", "evidence": "IS NOT NULL"}))
    accepted = assessment().model_copy(update={"requirements": (revise.requirements[0].model_copy(
        update={"status": RequirementStatus.SUPPORTED, "evidence": "incoming code"}),)})
    board, _, _, _, _ = run(["SELECT 1", "SELECT 2"], [revise, accepted])
    assert board.stage == "failed:validator" and board.selected_result is None


def test_intermediate_revision_cannot_erase_a_previous_requirement():
    first = Validation(verdict="REVISE", reason="wrong peer cohort", evidence="subject included",
        correction="Exclude the subject", missing_knowledge=(), requirements=(
            {"requirement": "exclude the subject", "status": "CONTRADICTED", "evidence": "included"},
            {"requirement": "only active members", "status": "SUPPORTED", "evidence": "active filter"}))
    second = Validation(verdict="REVISE", reason="wrong denominator", evidence="wrong aggregate",
        correction="Correct denominator", missing_knowledge=(), requirements=(
            {"requirement": "exclude the subject", "status": "SUPPORTED", "evidence": "excluded"},
            {"requirement": "correct denominator", "status": "UNMET", "evidence": "wrong aggregate"}))
    board, _, _, _, _ = run(["SELECT 1", "SELECT 2"], [first, second])
    assert board.stage == "failed:validator" and board.selected_result is None


@pytest.mark.parametrize("preserve", [True, False])
def test_requirements_survive_execution_error_during_semantic_correction(preserve):
    class ExecutorWithError:
        async def execute(self, request):
            if request.sql == "SELECT 2":
                return SqlOutcome(status=ExecutionStatus.EXECUTION_ERROR,
                    error=ErrorInfo(code="42883", message="incompatible types", stage="execute"))
            return SqlOutcome(status=ExecutionStatus.SUCCESS, result=typed_result("value", "integer"))

    revise = Validation(verdict="REVISE", reason="wrong peer cohort", evidence="subject is included",
        correction="Exclude the subject from its peer cohort", missing_knowledge=(), requirements=(
            {"requirement": "exclude the subject", "status": "CONTRADICTED", "evidence": "subject included"},
            {"requirement": "only active members", "status": "SUPPORTED", "evidence": "active filter"}))
    selected = revise.requirements if preserve else revise.requirements[:1]
    accepted = assessment().model_copy(update={"requirements": tuple(
        item.model_copy(update={"status": RequirementStatus.SUPPORTED}) for item in selected)})
    board, planner, _, validator, store = run(["SELECT 1", "SELECT 2", "SELECT 3"], [revise, accepted],
                                              executor=ExecutorWithError())
    assert planner.requests[2]["feedback"]["source"] == "executor"
    assert len(planner.requests[2]["previous_validation"]["requirements"]) == 2
    assert len(validator.requests[1]["correction_context"]["previous_validation"]["requirements"]) == 2
    if preserve:
        assert board.stage == "validated" and board.selected_result is not None
    else:
        assert board.stage == "failed:validator" and board.selected_result is None
        assert all(not saved[0].is_selected for saved in store.results.values())


@pytest.mark.parametrize("bad,good,requirement,wrong_rows,right_rows", [
    ("SELECT id, avg(value) OVER (PARTITION BY cohort) FROM members ORDER BY id",
     "SELECT a.id, (SELECT avg(b.value) FROM members b WHERE b.cohort = a.cohort AND b.id <> a.id) "
     "FROM members a ORDER BY a.id", "exclude the subject from its peers",
     [(1, 30.0), (2, 30.0), (3, 30.0)], [(1, 40.0), (2, 35.0), (3, 15.0)]),
    ("SELECT count(*) - count(DISTINCT cohort) FROM members",
     "SELECT count(*) FROM (SELECT cohort FROM members GROUP BY cohort HAVING count(*) > 1)",
     "count repeated groups", [(2,)], [(1,)]),
    ("SELECT id FROM members WHERE value < 0 AND id = 999",
     "SELECT id FROM members WHERE value < 0", "apply the requested filter without an extra restriction",
     [], []),
])
def test_synthetic_semantic_correction_with_independent_results(bad, good, requirement, wrong_rows, right_rows):
    # Scripted assessments verify workflow wiring; they do not measure the model's reasoning.
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE members (id integer, cohort text, value integer)")
    connection.executemany("INSERT INTO members VALUES (?, ?, ?)", [(1, "A", 10), (2, "A", 20), (3, "A", 60)])
    assert connection.execute(bad).fetchall() == wrong_rows
    assert connection.execute(good).fetchall() == right_rows

    class SyntheticExecutor:
        async def execute(self, request):
            cursor = connection.execute(request.sql)
            rows = cursor.fetchall()
            columns = tuple(Column(name=column[0], database_type="integer") for column in cursor.description)
            return SqlOutcome(status=ExecutionStatus.SUCCESS, result=QueryResult(columns=columns,
                rows=tuple(tuple(encode_value(value) for value in row) for row in rows),
                row_count=len(rows), is_complete=True))

    revise = Validation(verdict="REVISE", reason=requirement, evidence=f"SQL: {bad}",
        correction=f"Change SQL to {requirement}", missing_knowledge=(), requirements=(
            {"requirement": requirement, "status": "CONTRADICTED", "evidence": f"SQL: {bad}"},
            {"requirement": "preserve the requested scope", "status": "SUPPORTED", "evidence": "fixture"}))
    accepted = assessment().model_copy(update={"requirements": tuple(
        r.model_copy(update={"status": RequirementStatus.SUPPORTED, "evidence": f"SQL: {good}"})
        for r in revise.requirements)})
    board, planner, _, validator, _ = run([bad, good], [revise, accepted], executor=SyntheticExecutor())
    assert board.stage == "validated" and board.corrections_used == 1
    assert planner.requests[1]["previous_validation"]["requirements"][1]["requirement"] == "preserve the requested scope"
    assert validator.requests[1]["sql"] == good
    connection.close()


def test_empty_complete_result_can_be_accepted_when_semantics_are_supported():
    board, _, _, validator, _ = run(["SELECT 1 WHERE false"], [assessment()])
    assert board.stage == "validated"
    assert validator.requests[0]["execution"]["result"]["rows"] == []
    assert validator.requests[0]["execution"]["result"]["is_complete"]


@pytest.mark.parametrize("ambiguous", [True, False])
def test_planner_receives_selected_mapping_and_confirmed_scope(ambiguous):
    class MappingRetriever:
        async def retrieve(self, request):
            return RetrievalResult(items=(KnowledgeItem(knowledge_id="synthetic-map", rank=1,
                provenance="fixture", content="A means active; I means inactive"),))

    class ScriptedPlanner:
        async def run(self, request):
            assert "A means active" in str(request["knowledge"])
            assert request["history"][0]["reply"] == "Only active members"
            if ambiguous:
                return Plan(decision="CLARIFY", sql=None, reason="Which time period should be used?")
            return Plan(decision="PROCEED", sql="SELECT 1 WHERE 'A' = 'A'", reason="mapped")

    ctx, store = context(), MemoryStore()
    ctx = ctx.model_copy(update={"original_question": "Show members in the period",
        "interactions": (Interaction(clarification="Which members?", reply="Only active members"),)})
    validator = Validator([assessment()])
    board = asyncio.run(ProposedOrchestrator(Interpreter(), ScriptedPlanner(), MappingRetriever(), Executor(),
        EvidenceRecorder(store, ctx.run_id), store, "schema", validator=validator).run(ctx))
    if ambiguous:
        assert board.stage == "clarify" and not board.sql_candidates and not validator.requests
    else:
        assert board.stage == "validated"
        assert validator.requests[0]["history"][0]["reply"] == "Only active members"


@pytest.mark.parametrize("bad,good,requirement,evidence", [
    ("SELECT outgoing FROM transfer", "SELECT incoming FROM transfer", "incoming direction", "incoming codebook"),
    ("SELECT district FROM geography", "SELECT region FROM geography", "region grouping", "region mapping"),
    ("SELECT inclusive_mean FROM peers", "SELECT other_mean FROM peers", "exclude subject", "peer definition"),
    ("SELECT zero_is_null FROM sample", "SELECT null_only FROM sample", "null only", "missingness definition"),
    ("SELECT unordered FROM sample", "SELECT ordered FROM sample", "secondary ordering", "ordering requirement"),
    ("SELECT timestamp_bucket FROM sample", "SELECT date_bucket FROM sample", "date output", "output contract"),
    ("SELECT group_average FROM sample", "SELECT pooled_share FROM sample", "pooled denominator", "denominator requirement"),
])
def test_synthetic_defect_correction_preserves_independent_constraint(bad, good, requirement, evidence):
    # The fixture verdict is deliberately independent of the SQL generator; it is not a model accuracy claim.
    revise = Validation(verdict="REVISE", reason=requirement, evidence=evidence,
        correction=f"Correct {requirement}", missing_knowledge=(), requirements=(
            {"requirement": requirement, "status": "CONTRADICTED", "evidence": evidence},
            {"requirement": "preserve scope", "status": "SUPPORTED", "evidence": "scope predicate"}))
    accepted = assessment().model_copy(update={"requirements": tuple(
        r.model_copy(update={"status": RequirementStatus.SUPPORTED})
        for r in revise.requirements)})
    board, planner, _, validator, _ = run([bad, good], [revise, accepted])
    assert board.stage == "validated" and board.corrections_used == 1
    assert planner.requests[1]["previous_sql"] == bad
    assert planner.requests[1]["feedback"]["instruction"] == f"Correct {requirement}"
    assert validator.requests[1]["sql"] == good
    assert len(validator.requests[1]["correction_context"]["previous_validation"]["requirements"]) == 2
