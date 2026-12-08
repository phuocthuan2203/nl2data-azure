"""Deterministic contract tests; fixtures do not measure model semantic accuracy."""

import asyncio

import pytest
from pydantic import ValidationError

from app.contracts.models import Column, ExecutionStatus, Interaction, QueryResult, RetrievalResult, SqlOutcome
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
