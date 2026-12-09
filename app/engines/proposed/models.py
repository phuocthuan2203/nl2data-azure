"""Typed, run-local artifacts for the Proposed execution slice."""

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.contracts.models import Interaction, RetrievalResult, SqlOutcome


class Artifact(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Decision(StrEnum):
    PROCEED = "PROCEED"
    CLARIFY = "CLARIFY"
    REFUSE = "REFUSE"


class IntentAssessment(Artifact):
    decision: Decision
    intent: str = Field(min_length=1)
    knowledge_needs: tuple[str, ...]
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def nonblank(self):
        if not self.intent.strip() or not self.reason.strip():
            raise ValueError("Intent and reason must be nonblank")
        if any(not need.strip() for need in self.knowledge_needs):
            raise ValueError("Knowledge needs must be nonblank")
        return self


class Plan(Artifact):
    decision: Decision
    sql: str | None
    reason: str = Field(min_length=1)
    requirements: tuple[str, ...] = ()

    @model_validator(mode="after")
    def check_sql(self):
        if (self.decision == Decision.PROCEED) != bool(self.sql and self.sql.strip()):
            raise ValueError("SQL is required only for a proceeding plan")
        if any(not item.strip() for item in self.requirements):
            raise ValueError("Plan requirements must be nonblank")
        return self


class Candidate(Artifact):
    candidate_id: UUID
    sql: str
    reason: str


class Execution(Artifact):
    candidate_id: UUID
    result_id: UUID
    outcome: SqlOutcome
    evidence_span_id: UUID | None = None


class Verdict(StrEnum):
    ACCEPT = "ACCEPT"
    REVISE = "REVISE"
    CLARIFY = "CLARIFY"
    CANNOT_RESOLVE = "CANNOT_RESOLVE"


class RequirementStatus(StrEnum):
    SUPPORTED = "SUPPORTED"
    UNMET = "UNMET"
    CONTRADICTED = "CONTRADICTED"
    MISSING_EVIDENCE = "MISSING_EVIDENCE"


class SemanticRequirement(Artifact):
    requirement: str = Field(min_length=1)
    status: RequirementStatus
    evidence: str = Field(min_length=1)

    @model_validator(mode="after")
    def nonblank(self):
        if not self.requirement.strip() or not self.evidence.strip():
            raise ValueError("Requirement and evidence must be nonblank")
        return self


DIMENSIONS = ("entities", "relationships", "predicates", "encoded_values", "scope",
              "aggregation", "denominator", "null_handling", "ordering", "result_contract")


class DimensionAssessment(Artifact):
    dimension: str
    applicability: str
    evidence: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_dimension(self):
        if (self.dimension not in DIMENSIONS or self.applicability not in {"APPLICABLE", "NOT_APPLICABLE"}
                or not self.evidence.strip()):
            raise ValueError("Invalid validation dimension")
        return self


class Validation(Artifact):
    verdict: Verdict
    reason: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    correction: str | None
    missing_knowledge: tuple[str, ...]
    # Default allows historic boards to be read; new ACCEPTs are checked at the boundary.
    requirements: tuple[SemanticRequirement, ...] = ()
    dimension_assessments: tuple[DimensionAssessment, ...] = ()

    @model_validator(mode="after")
    def check_feedback(self):
        if not self.reason.strip() or not self.evidence.strip():
            raise ValueError("Reason and evidence must be nonblank")
        if self.verdict == Verdict.REVISE and not (self.correction and self.correction.strip()):
            raise ValueError("REVISE requires actionable correction")
        if self.verdict == Verdict.ACCEPT and (
            self.missing_knowledge or any(r.status != RequirementStatus.SUPPORTED for r in self.requirements)
        ):
            raise ValueError("ACCEPT requires supported requirements and no missing knowledge")
        if any(not need.strip() for need in self.missing_knowledge):
            raise ValueError("Missing knowledge needs must be specific and nonempty")
        return self


class ValidationRecord(Artifact):
    candidate_id: UUID
    result_id: UUID
    assessment: Validation
    invocation_id: UUID | None = None
    model_span_id: UUID | None = None


class CorrectionFeedback(Artifact):
    source: str
    candidate_id: UUID
    result_id: UUID
    issue: str
    evidence: str
    instruction: str
    missing_knowledge: tuple[str, ...] = ()


class ExecutionBoard(Artifact):
    run_id: UUID
    original_question: str
    interactions: tuple[Interaction, ...] = ()
    stage: str = "created"
    terminal_message: str | None = None
    intent_assessment: IntentAssessment | None = None
    retrieved_knowledge: tuple[RetrievalResult, ...] = ()
    active_knowledge_context: RetrievalResult | None = None
    plan: Plan | None = None
    sql_candidates: tuple[Candidate, ...] = ()
    execution_outcomes: tuple[Execution, ...] = ()
    validation_records: tuple[ValidationRecord, ...] = ()
    corrections_used: int = 0
    feedback: CorrectionFeedback | None = None
    evidence_span_ids: tuple[UUID, ...] = ()
    selected_result: UUID | None = None
