"""Deterministic contract tests; fixtures do not measure model semantic accuracy."""

import asyncio

import pytest
from pydantic import ValidationError

from app.contracts.models import ExecutionStatus, Interaction, QueryResult, RetrievalResult, SqlOutcome
from app.engines.proposed.models import IntentAssessment, Plan, Validation
from app.engines.proposed.orchestrator import ProposedOrchestrator
from app.observability.recorder import EvidenceRecorder
from test_core import MemoryStore, context


def assessment(verdict="ACCEPT", status="SUPPORTED", *, missing=(), correction=None):
    return Validation(verdict=verdict, reason="fixture", evidence="fixture evidence",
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


def run(statements, outputs, quota=2, interactions=(), question="What is the total of eligible invoices?"):
    ctx, store = context(), MemoryStore()
    ctx = ctx.model_copy(update={"original_question": question,
        "interactions": interactions,
        "profile": ctx.profile.model_copy(update={"max_correction_attempts": quota})})
    planner, retriever, validator = Planner(statements), Retriever(), Validator(outputs)
    board = asyncio.run(ProposedOrchestrator(Interpreter(), planner, retriever, Executor(),
        EvidenceRecorder(store, ctx.run_id), store, "synthetic schema", validator=validator).run(ctx))
    return board, planner, retriever, validator, store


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
    contradiction = Validation(verdict="REVISE", reason="Intent omits the euro restriction",
        evidence="Confirmed clarification requires euros", correction="Filter to euros",
        missing_knowledge=(), requirements=({"requirement": "only euros",
        "status": "CONTRADICTED", "evidence": "The current candidate has no currency filter"},))
    board, _, _, validator, _ = run(["SELECT 1", "SELECT 2"], [contradiction, assessment()],
                                     interactions=(interaction,))
    assert board.stage == "validated"
    assert validator.requests[0]["history"] == [{"clarification": "Which currency?", "reply": "Only euros"}]
    assert validator.requests[1]["correction_context"]["previous_validation"]["requirements"][0]["status"] == "CONTRADICTED"


def test_relationship_mapping_missing_triggers_targeted_retrieval():
    revise = Validation(verdict="REVISE", reason="Employee assignment does not establish manager role",
        evidence="The relationship mapping is absent", correction="Retrieve the manager role mapping",
        missing_knowledge=("Meaning of manager role in employee assignments",), requirements=({
            "requirement": "count department managers", "status": "MISSING_EVIDENCE",
            "evidence": "No role mapping supplied"},))
    accepted = Validation(verdict="ACCEPT", reason="supported", evidence="mapping and SQL",
        correction=None, missing_knowledge=(), requirements=({"requirement": "count department managers",
        "status": "SUPPORTED", "evidence": "role mapping and SQL"},))
    board, _, retriever, _, _ = run(["SELECT 1", "SELECT 2"], [revise, accepted],
                                     question="How many department managers are there?")
    assert board.stage == "validated"
    assert retriever.requests[1].needs == ("Meaning of manager role in employee assignments",)
